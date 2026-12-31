# Third-party notices

switch2-remote is released under the [MIT License](https://github.com/seungwook0417/switch2-remote/blob/main/LICENSE). This file lists code by others in `nxbt/` and the software inside the published `nxbt` image. Each part keeps its own license.

## Code in this folder

| File | Based on | License |
|---|---|---|
| `hd_rumble.py` | HD Rumble decoder of [MissionControl](https://github.com/ndeadly/MissionControl), Copyright (c) 2020-2026 ndeadly. Frequency attenuation of the yuzu SDL driver, Copyright 2018 Citra Emulator Project (GPL-2.0-or-later) | GPL-2.0-only, full text in `LICENSE-GPL-2.0.txt`. The Python file is the source code |
| `web/sharpen.js` (shader) | [AMD FidelityFX CAS](https://github.com/GPUOpen-Effects/FidelityFX-CAS), Copyright (c) 2017-2019 Advanced Micro Devices, Inc. | MIT, text below |

`Dockerfile` installs [NXBT](https://github.com/Brikwerk/nxbt) 0.1.4 (MIT, Copyright (c) 2019 Reece Walsh) and changes it with the `sed` lines in that file.

### AMD FidelityFX CAS

```text
Copyright (c) 2017-2019 Advanced Micro Devices, Inc. All rights reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

## Python packages in the image

Versions are in `requirements.txt`. The license text of each package is in its `*.dist-info` folder under `/usr/local/lib/python3.11/site-packages`.

| License | Packages |
|---|---|
| Apache-2.0 | aiohttp (with parts under MIT), aiosignal, frozenlist, google-crc32c, multidict, propcache, pyOpenSSL, yarl |
| Apache-2.0 or BSD (your choice) | cryptography, packaging |
| BSD-3-Clause | aioice, aiortc, av, idna, psutil, pycparser, pylibsrtp |
| MIT | attrs, blessed, ifaddr, nxbt, pyee, wcwidth |
| MIT-0 | cffi |
| MIT, and GPL-2.0-or-later or AFL-2.1 for one part | dbus-python |
| ISC | dnspython |
| MPL-2.0 | jinxed |
| PSF-2.0 | aiohappyeyeballs, typing_extensions |

The `av` package also contains FFmpeg, x264 and x265 (GPL-2.0-or-later), and other codec libraries. How they are built, and from which source code: [pyav-ffmpeg](https://github.com/PyAV-Org/pyav-ffmpeg). This build of FFmpeg reports LGPL-3.0-or-later, but it is linked with x264 and x265, so the combined work is under GPL-3.0-or-later. The full text is in the image at `/usr/share/common-licenses/GPL-3`.

`cryptography` and `pylibsrtp` also contain OpenSSL (Apache-2.0). The full text is in the image at `/usr/share/common-licenses/Apache-2.0`. `pylibsrtp` also contains libsrtp (BSD-3-Clause, text below).

Python, pip, setuptools, and wheel come with the base image. Python is under PSF-2.0, with the text in `/usr/local/lib/python3.11/LICENSE.txt`. pip, setuptools, and wheel are under MIT, with the text in their `*.dist-info` folders.

### libsrtp

```text
Copyright (c) 2001-2017 Cisco Systems, Inc.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

  Redistributions of source code must retain the above copyright
  notice, this list of conditions and the following disclaimer.

  Redistributions in binary form must reproduce the above
  copyright notice, this list of conditions and the following
  disclaimer in the documentation and/or other materials provided
  with the distribution.

  Neither the name of the Cisco Systems, Inc. nor the names of its
  contributors may be used to endorse or promote products derived
  from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
COPYRIGHT HOLDERS OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT,
INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Debian packages in the image

The image is based on `python:3.11-slim-bookworm` and adds the Debian packages listed in `Dockerfile`, such as BlueZ, iproute2, and GCC. Many of them are under the GPL or LGPL. The license of each package is in `/usr/share/doc/<package>/copyright` in the image. Its source code is available from Debian: `dpkg -l` shows the installed version, and `https://snapshot.debian.org` keeps the source of every version.
