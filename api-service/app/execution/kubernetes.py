from kubernetes import client, config


def load_config() -> None:
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()


def delete_job(batch: client.BatchV1Api, name: str, namespace: str) -> None:
    try:
        batch.delete_namespaced_job(name, namespace, propagation_policy="Foreground")
    except client.ApiException as exc:
        if exc.status != 404:
            raise


def delete_namespace(core: client.CoreV1Api, namespace: str) -> None:
    try:
        core.delete_namespace(namespace, propagation_policy="Foreground")
    except client.ApiException as exc:
        if exc.status != 404:
            raise
