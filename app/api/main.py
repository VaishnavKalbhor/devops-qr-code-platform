from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import qrcode
import boto3
import os
import hashlib
from io import BytesIO
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

origins = [
    "http://localhost:3000"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_KEY")
AWS_REGION = os.getenv("AWS_REGION", "eu-central-1")
BUCKET_NAME = "devops-qr-app-vaishnav-26"  # 

if not AWS_ACCESS_KEY or not AWS_SECRET_KEY:
    raise ValueError("AWS credentials are missing in the .env file")

s3 = boto3.client(
    "s3",
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
    region_name=AWS_REGION
)


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in ["http", "https"] and bool(parsed.netloc)
    except Exception:
        return False


def generate_file_name(url: str) -> str:
    url_hash = hashlib.sha256(url.strip().encode("utf-8")).hexdigest()
    return f"qr_codes/{url_hash}.png"


def get_s3_url(bucket_name: str, region: str, file_name: str) -> str:
    if region == "us-east-1":
        return f"https://{bucket_name}.s3.amazonaws.com/{file_name}"
    return f"https://{bucket_name}.s3.{region}.amazonaws.com/{file_name}"


@app.post("/generate-qr/")
async def generate_qr(url: str):
    if not is_valid_url(url):
        raise HTTPException(status_code=400, detail="Invalid URL. Please enter a full URL starting with http:// or https://")

    file_name = generate_file_name(url)
    s3_url = get_s3_url(BUCKET_NAME, AWS_REGION, file_name)

    try:
        # Check if QR already exists in S3
        try:
            s3.head_object(Bucket=BUCKET_NAME, Key=file_name)
            return {"qr_code_url": s3_url, "message": "QR code already exists"}
        except s3.exceptions.ClientError:
            pass

        # Generate QR Code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")

        # Save QR code to memory
        img_byte_arr = BytesIO()
        img.save(img_byte_arr, format="PNG")
        img_byte_arr.seek(0)

        # Upload to S3
        s3.put_object(
            Bucket=BUCKET_NAME,
            Key=file_name,
            Body=img_byte_arr.getvalue(),
            ContentType="image/png",
            ACL="public-read"
        )

        return {"qr_code_url": s3_url, "message": "QR code generated successfully"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))