CONFIG_SCHEMA_VERSION = "1.0"
REDIS_NAMESPACE_VERSION = "v1"


def namespaced_key(*parts: str) -> str:
    joined = ":".join(part for part in parts if part)
    return f"{REDIS_NAMESPACE_VERSION}:{joined}"
