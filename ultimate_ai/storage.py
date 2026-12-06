from mimetypes import guess_type
from pathlib import PurePosixPath
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from storage3 import SyncStorageClient


class PrivateUploads(Storage):
    def __init__(self, url, key, bucket):
        client = SyncStorageClient(
            url.rstrip("/") + "/storage/v1/",
            {"apikey": key, "Authorization": f"Bearer {key}"},
        )
        self.bucket = client.from_(bucket)

    def get_available_name(self, name, max_length=None):
        # Keep personal filenames out of links and avoid duplicate upload names.
        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        if len(suffix) > 10 or not suffix[1:].isalnum():
            suffix = ""
        return str(path.with_name(uuid4().hex + suffix))

    def _save(self, name, content):
        content.seek(0)
        self.bucket.upload(
            name,
            content.read(),
            file_options={"content-type": guess_type(name)[0] or "application/octet-stream"},
        )
        return name

    def _open(self, name, mode="rb"):
        if mode != "rb":
            raise ValueError("Private uploads support binary reads only.")
        return ContentFile(self.bucket.download(name), name=name)

    def exists(self, name):
        return self.bucket.exists(name)

    def size(self, name):
        return self.bucket.info(name)["metadata"]["size"]

    def delete(self, name):
        self.bucket.remove([name])

    def url(self, name):
        return self.bucket.create_signed_url(name, 300)["signedURL"]
