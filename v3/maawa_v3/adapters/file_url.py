from .base import AdapterError, Found


def discover(source, fetcher):
    if not source.endpoint:
        raise AdapterError(f"{source.id}: file_url source has no endpoint")
    return [Found(url=source.endpoint, title=source.name)]
