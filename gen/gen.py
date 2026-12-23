# BSD 3-Clause License
#
# Copyright (c) 2021-2022, The Regents of the University of California (Regents)
# All Rights Reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its
#    contributors may be used to endorse or promote products derived from
#    this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Ported to Python from src/main/scala/noc/NoC.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from configs import C
from emit import emit

DEFAULT = [0, 2, 5, 7, 8, 12, 14, 17, 21, 22, 27, 28, 35, 36, 37, 38, 39, 40, 42, 49, 50, 51, 52, 55, 56, 57, 58]
UPSTREAM = "c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510"


def header(root):
    lic = open(os.path.join(root, "LICENSE")).read().rstrip("\n").split("\n")
    lines = [("// " + l).rstrip() for l in lic]
    lines.append("// Ported to Veryl from src/main/scala/noc/NoC.scala, src/main/scala/noc/Parameters.scala and "
                 "src/main/scala/test/Configs.scala at %s." % UPSTREAM)
    return "\n".join(lines)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = sys.argv[1:]
    outdir = os.path.join(root, "src", "configs")
    if len(args) >= 2 and args[0] == "--out":
        outdir = args[1]
        args = args[2:]
    if args == ["all"]:
        ids = sorted(C)
    else:
        ids = [int(a) for a in args] or DEFAULT
    os.makedirs(outdir, exist_ok=True)
    hdr = header(root)
    for i in ids:
        name = "NoCTestConfig%02d" % i
        try:
            text, noc = emit(name, C[i], hdr)
        except NotImplementedError as e:
            print("TestConfig%02d: skipped (%s)" % (i, e))
            continue
        with open(os.path.join(outdir, name + ".veryl"), "w") as f:
            f.write(text)
        print("TestConfig%02d: %s, %d routers, %d channels, %d bytes" % (i, name, len(noc.routers), len(noc.channels),
                                                                        len(text)))


if __name__ == "__main__":
    main()
