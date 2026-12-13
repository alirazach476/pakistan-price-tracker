"""Raw (bronze) and parsed file storage: Cloudflare R2, or ./data when R2 is not configured."""
import os
from pathlib import Path

R2_VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY", "R2_SECRET_KEY", "R2_BUCKET")


class LocalStorage:
    def __init__(self, root="data"):
        self.root = Path(root)

    def put(self, key: str, body: bytes) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "xb") as f:  # raw files are never overwritten
            f.write(body)
        return str(path)


class R2Storage:
    def __init__(self, account_id, access_key, secret_key, bucket):
        import boto3

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
        )

    def put(self, key: str, body: bytes) -> str:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body)
        return f"r2://{self.bucket}/{key}"


def get_storage():
    values = [os.environ.get(v) for v in R2_VARS]
    if all(values):
        return R2Storage(*values)
    if any(values):
        # Falling back silently would lose data on a throwaway CI runner.
        missing = [n for n, v in zip(R2_VARS, values) if not v]
        raise RuntimeError(f"R2 is only partly configured; missing: {', '.join(missing)}")
    return LocalStorage()
