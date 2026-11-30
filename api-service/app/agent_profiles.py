from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResourceProfile:
    cpu_request: str
    memory_request: str
    ephemeral_storage_request: str
    cpu_limit: str
    memory_limit: str
    ephemeral_storage_limit: str


@dataclass(frozen=True)
class AIProvider:
    name: str
    base_url: str
    model: str
    secret_path: str
    secret_key: str
    secret_env: str
    egress_fqdns: tuple[str, ...]
    config: dict[str, Any]


@dataclass(frozen=True)
class AgentProfile:
    """Runtime contract for one isolated agent type.

    The ConfigMap is intentionally the source of truth for this PoC. It can be
    replaced by an AgentProfile CRD later without changing Temporal workflows.
    """

    name: str
    image: str
    image_pull_policy: str
    runtime_class_name: str
    service_account_name: str
    model: str
    vault_role: str
    vault_secret_path: str
    egress_fqdns: tuple[str, ...]
    resources: ResourceProfile
    config: dict[str, Any]
    provider: AIProvider | None = None

    @classmethod
    def from_config_map(cls, data: dict[str, str]) -> "AgentProfile":
        required = {
            "profile", "image", "imagePullPolicy", "runtimeClassName",
            "serviceAccountName", "model", "vaultRole", "vaultSecretPath",
            "egressFQDNs", "cpuRequest", "memoryRequest",
            "ephemeralStorageRequest", "cpuLimit", "memoryLimit",
            "ephemeralStorageLimit",
        }
        missing = required.difference(data)
        if missing:
            raise RuntimeError(f"agent profile is missing: {sorted(missing)}")
        fqdns = tuple(item.strip() for item in data["egressFQDNs"].split(",") if item.strip())
        if not fqdns:
            raise RuntimeError("agent profile must allow at least one egress FQDN")
        return cls(
            name=data["profile"],
            image=data["image"],
            image_pull_policy=data["imagePullPolicy"],
            runtime_class_name=data["runtimeClassName"],
            service_account_name=data["serviceAccountName"],
            model=data["model"],
            vault_role=data["vaultRole"],
            vault_secret_path=data["vaultSecretPath"],
            egress_fqdns=fqdns,
            resources=ResourceProfile(
                cpu_request=data["cpuRequest"],
                memory_request=data["memoryRequest"],
                ephemeral_storage_request=data["ephemeralStorageRequest"],
                cpu_limit=data["cpuLimit"],
                memory_limit=data["memoryLimit"],
                ephemeral_storage_limit=data["ephemeralStorageLimit"],
            ),
            config={},
        )

    @classmethod
    def from_registry(cls, data: dict[str, object], providers: dict[str, object] | None = None) -> "AgentProfile":
        resources = data.get("resources")
        if not isinstance(resources, dict):
            raise RuntimeError(f"profile {data.get('name', '<unknown>')} has no resources")
        required = {"name", "image", "imagePullPolicy", "runtimeClassName", "serviceAccountName"}
        missing = required.difference(data)
        if missing:
            raise RuntimeError(f"agent profile is missing: {sorted(missing)}")
        provider = None
        provider_name = data.get("aiProvider")
        if provider_name:
            provider_data = (providers or {}).get(str(provider_name))
            if not isinstance(provider_data, dict):
                raise RuntimeError(f"AI provider is not registered: {provider_name}")
            provider_config = provider_data.get("config", {})
            provider = AIProvider(
                name=str(provider_name),
                base_url=str(provider_data["baseURL"]),
                model=str(provider_data["model"]),
                secret_path=str(provider_data.get("secretPath", "")),
                secret_key=str(provider_data.get("secretKey", "")),
                secret_env=str(provider_data.get("secretEnv", "")),
                egress_fqdns=tuple(provider_data.get("egressFQDNs", [])),
                config=dict(provider_config) if isinstance(provider_config, dict) else {},
            )
        egress = provider.egress_fqdns if provider else data.get("egressFQDNs", [])
        if not isinstance(egress, (list, tuple)) or any(not isinstance(item, str) for item in egress):
            raise RuntimeError(f"profile {data['name']} has invalid egressFQDNs")
        return cls(
            name=str(data["name"]),
            image=str(data["image"]),
            image_pull_policy=str(data["imagePullPolicy"]),
            runtime_class_name=str(data["runtimeClassName"]),
            service_account_name=str(data["serviceAccountName"]),
            model=provider.model if provider else str(data.get("model", "")),
            vault_role=str(data.get("vaultRole", "")),
            vault_secret_path=provider.secret_path if provider else str(data.get("vaultSecretPath", "")),
            egress_fqdns=tuple(egress),
            resources=ResourceProfile(
                cpu_request=str(resources["cpuRequest"]),
                memory_request=str(resources["memoryRequest"]),
                ephemeral_storage_request=str(resources["ephemeralStorageRequest"]),
                cpu_limit=str(resources["cpuLimit"]),
                memory_limit=str(resources["memoryLimit"]),
                ephemeral_storage_limit=str(resources["ephemeralStorageLimit"]),
            ),
            config={**(provider.config if provider else {}), **(
                dict(data.get("config", {}))
                if isinstance(data.get("config", {}), dict)
                else {}
            )},
            provider=provider,
        )
