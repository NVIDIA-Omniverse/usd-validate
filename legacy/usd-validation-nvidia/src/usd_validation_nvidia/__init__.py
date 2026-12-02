# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#


def __getattr__(name: str):
    # Legacy plugins may import this module before its re-exports are populated.
    import usd_validate

    return getattr(usd_validate, name)


import usd_validate
from usd_validate import *  # noqa: F403

__all__ = usd_validate.__all__
