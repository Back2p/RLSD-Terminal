"""Small pinned-runtime import and CUDA sanity check.

This intentionally does not load a model or start Ray.  It verifies that the
server-side venv can import the exact SkyRL/Endless runtime dependencies and
see the explicitly selected GPU.
"""

import importlib.metadata as metadata


def main() -> None:
    import ray
    import torch
    import vllm
    import skyrl_gym
    import skyrl_train

    package_names = (
        "ray",
        "torch",
        "vllm",
        "skyrl-train",
        "skyrl-gym",
        "transformers",
        "flash-attn",
        "flashinfer-python",
        "xformers",
    )
    for name in package_names:
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            version = "NOT_INSTALLED"
        print(f"{name}={version}")

    print(f"ray_import={ray.__file__}")
    print(f"vllm_import={vllm.__file__}")
    print(f"skyrl_train_import={skyrl_train.__file__}")
    print(f"skyrl_gym_import={skyrl_gym.__file__}")
    print(f"torch_cuda_available={torch.cuda.is_available()}")
    print(f"torch_cuda_device_count={torch.cuda.device_count()}")
    if not torch.cuda.is_available() or torch.cuda.device_count() < 1:
        raise RuntimeError("selected CUDA device is unavailable")
    print(f"torch_cuda_device_name={torch.cuda.get_device_name(0)}")
    tensor = torch.ones((2, 2), device="cuda")
    print(f"torch_cuda_canary_sum={tensor.sum().item()}")


if __name__ == "__main__":
    main()
