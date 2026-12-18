"""Copy database backups to an S3-compatible backup bucket, list, download and prune them.

Run with the app's Python, as the store user, with the secrets file loaded
(nightly-backup.sh does this):

    python deploy/offsite_backup.py upload FILE
    python deploy/offsite_backup.py list
    python deploy/offsite_backup.py download NAME TARGET_FOLDER
    python deploy/offsite_backup.py prune --keep-days 30

Uses BACKUP_S3_BUCKET, BACKUP_S3_ACCESS_KEY_ID, BACKUP_S3_SECRET_ACCESS_KEY and, if needed,
BACKUP_S3_ENDPOINT_URL and BACKUP_S3_REGION. These keys are separate from the site's
storage keys and should reach only the backup bucket.
"""

import argparse
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import boto3

PREFIX = "database/"


def bucket():
    session = boto3.session.Session(
        aws_access_key_id=os.environ["BACKUP_S3_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["BACKUP_S3_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("BACKUP_S3_REGION") or None,
    )
    s3 = session.resource("s3", endpoint_url=os.environ.get("BACKUP_S3_ENDPOINT_URL") or None)
    return s3.Bucket(os.environ["BACKUP_S3_BUCKET"])


def upload(path):
    path = Path(path)
    bucket().upload_file(str(path), PREFIX + path.name)
    print(f"Copied {path.name} to the backup bucket.")


def list_backups():
    for item in sorted(bucket().objects.filter(Prefix=PREFIX), key=lambda o: o.last_modified):
        print(f"{item.last_modified:%Y-%m-%d %H:%M}  {item.size:>12}  {item.key[len(PREFIX) :]}")


def download(name, folder):
    if "/" in name or "\\" in name:
        sys.exit("Give the file name only, as 'list' shows it.")
    target = Path(folder) / name
    bucket().download_file(PREFIX + name, str(target))
    print(target)


def prune(keep_days):
    cutoff = datetime.now(UTC) - timedelta(days=keep_days)
    old = [o for o in bucket().objects.filter(Prefix=PREFIX) if o.last_modified < cutoff]
    for item in old:
        item.delete()
        print(f"Deleted {item.key[len(PREFIX) :]} (older than {keep_days} days).")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("upload").add_argument("file")
    commands.add_parser("list")
    get = commands.add_parser("download")
    get.add_argument("name")
    get.add_argument("folder")
    keep = commands.add_parser("prune")
    keep.add_argument("--keep-days", type=int, required=True)
    args = parser.parse_args()

    if args.command == "upload":
        upload(args.file)
    elif args.command == "list":
        list_backups()
    elif args.command == "download":
        download(args.name, args.folder)
    else:
        if args.keep_days < 1:
            sys.exit("--keep-days must be at least 1.")
        prune(args.keep_days)


if __name__ == "__main__":
    main()
