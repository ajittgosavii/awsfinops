#!/bin/bash
# Deploy DB Perf Agent to EC2 t3.large (us-west-1)
# Account: 448549863273
# Domain: dbperf.aieksops.com
# Ports: 8400 (backend), 8401 (frontend), 80/443 (nginx)

set -e

EC2_USER="${EC2_USER:-ubuntu}"
EC2_HOST="${EC2_HOST:-YOUR_EC2_IP}"
KEY_FILE="${KEY_FILE:-~/.ssh/dbperf-key.pem}"
APP_DIR="/opt/db-perf-agent"

echo "==> Deploying DB Perf Agent to $EC2_HOST"

# 1. Copy app to EC2
echo "==> Copying files..."
ssh -i "$KEY_FILE" "$EC2_USER@$EC2_HOST" "mkdir -p $APP_DIR"
rsync -avz --exclude node_modules --exclude __pycache__ --exclude .git \
  -e "ssh -i $KEY_FILE" \
  ./ "$EC2_USER@$EC2_HOST:$APP_DIR/"

# 2. SSH and deploy
ssh -i "$KEY_FILE" "$EC2_USER@$EC2_HOST" << 'REMOTE'
set -e
APP_DIR="/opt/db-perf-agent"
cd $APP_DIR

# Install Docker if needed
if ! command -v docker &>/dev/null; then
  echo "==> Installing Docker..."
  curl -fsSL https://get.docker.com | sh
  sudo usermod -aG docker ubuntu
  newgrp docker
fi

# Install docker-compose if needed
if ! command -v docker-compose &>/dev/null && ! docker compose version &>/dev/null; then
  echo "==> Installing docker compose plugin..."
  sudo apt-get update -qq
  sudo apt-get install -y docker-compose-plugin
fi

# Create .env if not exists
if [ ! -f .env ]; then
  cp .env.example .env
  echo ""
  echo "!!! IMPORTANT: Edit .env and set OPENAI_API_KEY before enabling real AI mode"
  echo "!!! Run: nano /opt/db-perf-agent/.env"
fi

# Initial SSL cert (if domain is live)
DOMAIN="dbperf.aieksops.com"
if [ ! -d "/etc/letsencrypt/live/$DOMAIN" ]; then
  echo "==> Getting SSL cert for $DOMAIN..."
  sudo apt-get install -y certbot -qq
  # Run once without nginx to get cert
  sudo certbot certonly --standalone -d $DOMAIN --non-interactive --agree-tos -m admin@aieksops.com || true
fi

echo "==> Building and starting containers..."
docker compose build --no-cache
docker compose up -d

echo "==> Waiting for services..."
sleep 15
docker compose ps

echo ""
echo "==> Deployment complete!"
echo "    Backend:  http://$DOMAIN/api/health"
echo "    Frontend: https://$DOMAIN"
echo "    Backend direct: http://$(curl -s ifconfig.me):8400/health"
REMOTE

echo ""
echo "==> Done! Application deployed to https://dbperf.aieksops.com"
echo ""
echo "EC2 Setup (if fresh instance):"
echo "  AMI: Ubuntu 22.04 LTS"
echo "  Instance type: t3.large (2 vCPU, 8GB RAM)"
echo "  Region: us-west-1"
echo "  Security group ports: 22, 80, 443, 8400, 8401"
echo ""
echo "To enable real AI mode:"
echo "  ssh -i $KEY_FILE $EC2_USER@$EC2_HOST"
echo "  nano /opt/db-perf-agent/.env"
echo "  # Set OPENAI_API_KEY and MOCK_MODE=false"
echo "  docker compose restart backend"
