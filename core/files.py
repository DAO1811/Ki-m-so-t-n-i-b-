"""The one entry point for storing and reading attached files (v133).

Chat, deviations and rental store files and read them back (the database or
the connected Google Drive) through here, instead of reaching into the
warehouse module (inventory), where file storage is still kept today. When it
later moves out of the warehouse module, only this file changes. Behaviour is
exactly that of inventory.media and inventory.drive: each function below hands
the call over unchanged.
"""

# Also StoredFile, the table of stored files (see __getattr__ below).
__all__ = ["download", "store_file", "validate_upload"]


def validate_upload(upload, *, photo=False):
    from inventory import media

    return media.validate_upload(upload, photo=photo)


def store_file(validated, context, filename):
    from inventory import media

    return media.store_file(validated, context, filename)


def download(file):
    from inventory import drive

    return drive.download(file)


def __getattr__(name):
    # The table is looked up on first use, so importing this file never needs
    # the models to be loaded.
    if name == "StoredFile":
        from inventory.models import StoredFile

        return StoredFile
    raise AttributeError(name)
