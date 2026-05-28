# AI 短剧工场 — 部署说明

## 服务器初始化

```bash
apt update && apt install -y nginx certbot python3 python3-pip postgresql

# 创建数据库
sudo -u postgres createdb ai_duanju
sudo -u postgres psql -c "ALTER USER postgres PASSWORD 'postgres';"

# 部署代码
git clone <你的仓库> /var/www/ai-duanju
cd /var/www/ai-duanju/backend
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入真实配置

# 初始化数据库
alembic upgrade head

# 配置 SSL
certbot --nginx -d yourdomain.com

# 启动服务
cp deploy/ai-duanju.service /etc/systemd/system/
systemctl enable ai-duanju
systemctl start ai-duanju

# 配置 Nginx
cp deploy/nginx.conf /etc/nginx/sites-available/ai-duanju
ln -s /etc/nginx/sites-available/ai-duanju /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```
