# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import usd_profiles.codegen
from usd_profiles.codegen import *  # noqa: F403

__all__ = usd_profiles.codegen.__all__

from usd_profiles.codegen.__main__ import main

if __name__ == "__main__":
    import sys

    sys.exit(main())
