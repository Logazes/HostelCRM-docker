#!/bin/sh
set -e

if [ -n "${POSTGRES_HOST:-}" ]; then
  echo "Waiting for PostgreSQL at ${POSTGRES_HOST}:${POSTGRES_PORT:-5432}..."
  python - <<'EOF'
import os
import time
import psycopg

host = os.environ.get("POSTGRES_HOST", "db")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
user = os.environ.get("POSTGRES_USER", "hostel")
password = os.environ.get("POSTGRES_PASSWORD", "hostel")
dbname = os.environ.get("POSTGRES_DB", "hostelcrm")

for attempt in range(30):
    try:
        with psycopg.connect(host=host, port=port, user=user, password=password, dbname=dbname, connect_timeout=2):
            break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("PostgreSQL did not become ready in time")
EOF
fi

if [ -n "${S3_BUCKET_NAME:-}" ] && [ "${S3_AUTO_CREATE_BUCKET:-0}" = "1" ]; then
  echo "Ensuring S3 bucket ${S3_BUCKET_NAME} exists..."
  python - <<'EOF'
import json
import os
import time
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

bucket = os.environ["S3_BUCKET_NAME"]
endpoint = os.environ.get("S3_ENDPOINT_URL") or None
region = os.environ.get("S3_REGION_NAME", "us-east-1")
access_key = os.environ.get("S3_ACCESS_KEY_ID", "")
secret_key = os.environ.get("S3_SECRET_ACCESS_KEY", "")
addressing = os.environ.get("S3_ADDRESSING_STYLE", "path")

client = boto3.client(
    "s3",
    endpoint_url=endpoint,
    region_name=region,
    aws_access_key_id=access_key,
    aws_secret_access_key=secret_key,
    config=Config(s3={"addressing_style": addressing}, signature_version="s3v4"),
)

for _ in range(30):
    try:
        client.head_bucket(Bucket=bucket)
        break
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in ("404", "NoSuchBucket"):
            client.create_bucket(Bucket=bucket)
            break
        time.sleep(1)
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("S3 storage did not become ready in time")

policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {"AWS": ["*"]},
            "Action": ["s3:GetObject"],
            "Resource": [f"arn:aws:s3:::{bucket}/*"],
        }
    ],
}
try:
    client.put_bucket_policy(Bucket=bucket, Policy=json.dumps(policy))
except Exception as exc:
    print(f"Warning: could not set public read policy on bucket {bucket}: {exc}")
EOF
fi

python manage.py migrate --noinput
python manage.py check

if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  python manage.py shell -c "
import os
from django.contrib.auth import get_user_model
User = get_user_model()
username = os.environ['DJANGO_SUPERUSER_USERNAME']
password = os.environ['DJANGO_SUPERUSER_PASSWORD']
email = os.environ.get('DJANGO_SUPERUSER_EMAIL', '')
if not User.objects.filter(username=username).exists():
    User.objects.create_superuser(username=username, email=email, password=password)
"
fi

exec "$@"
