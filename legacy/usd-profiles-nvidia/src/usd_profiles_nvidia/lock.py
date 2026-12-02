# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import usd_profiles.lock
from usd_profiles.lock import *  # noqa: F403

__all__ = usd_profiles.lock.__all__

from usd_profiles.lock.__main__ import main

if __name__ == "__main__":
    import sys

    sys.exit(main())
