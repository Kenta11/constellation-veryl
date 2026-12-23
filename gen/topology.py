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
# Ported to Python from src/main/scala/topology/Topologies.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
import math


def sdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def smod(a, b):
    return a - b * sdiv(a, b)


class UnidirectionalLine:
    def __init__(self, n, skips=()):
        self.nNodes = n
        self.skips = list(skips)

    def topo(self, src, dest):
        return dest - src == 1 or (dest > src and (src, dest) in self.skips)


class BidirectionalLine:
    def __init__(self, n):
        self.nNodes = n

    def topo(self, src, dest):
        return abs(dest - src) == 1


class UnidirectionalTorus1D:
    def __init__(self, n):
        self.nNodes = n

    def topo(self, src, dest):
        return smod(dest - src + self.nNodes, self.nNodes) == 1


class BidirectionalTorus1D:
    def __init__(self, n):
        self.nNodes = n

    def topo(self, src, dest):
        n = self.nNodes
        return smod(dest + n - src, n) == 1 or smod(src + n - dest, n) == 1


class Butterfly:
    def __init__(self, kAry, nFly):
        self.kAry = kAry
        self.nFly = nFly
        self.height = kAry ** (nFly - 1)
        self.nNodes = self.height * nFly
        self.table = [[(i // kAry ** n) % kAry for n in range(nFly)] for i in range(kAry ** nFly)]
        self.channels = []
        for i in range(1, nFly):
            row = []
            for e in self.table:
                upd = list(e)
                upd[i] = e[0]
                row.append((self.digits_to_num(e[1:]), self.digits_to_num(upd[1:])))
            self.channels.append(row)

    def digits_to_num(self, dig):
        return sum(d * self.kAry ** i for i, d in enumerate(dig))

    def topo(self, src, dest):
        srcX, srcY = src // self.height, src % self.height
        destX, destY = dest // self.height, dest % self.height
        if srcX < self.nFly - 1 and destX == srcX + 1:
            return (srcY, destY) in self.channels[srcX]
        return False


class BidirectionalTree:
    def __init__(self, height, dAry=2):
        self.height = height
        self.dAry = dAry
        self.nNodes = int((dAry * dAry ** height - 1) / (dAry - 1))

    def topo(self, src, dest):
        d = self.dAry
        dst_child = dest in [src * d + c for c in range(1, d + 1)]
        src_child = src in [dest * d + c for c in range(1, d + 1)]
        return src_child or dst_child


class Mesh2D:
    mesh_like = True

    def __init__(self, nX, nY):
        self.nX, self.nY = nX, nY
        self.nNodes = nX * nY

    def topo(self, src, dst):
        sx, sy = src % self.nX, src // self.nX
        dx, dy = dst % self.nX, dst // self.nX
        return (sx == dx and abs(sy - dy) == 1) or (sy == dy and abs(sx - dx) == 1)


class UnidirectionalTorus2D:
    mesh_like = True

    def __init__(self, nX, nY):
        self.nX, self.nY = nX, nY
        self.nNodes = nX * nY

    def topo(self, src, dst):
        sx, sy = src % self.nX, src // self.nX
        dx, dy = dst % self.nX, dst // self.nX
        return ((sy == dy and UnidirectionalTorus1D(self.nX).topo(sx, dx)) or
                (sx == dx and UnidirectionalTorus1D(self.nY).topo(sy, dy)))


class BidirectionalTorus2D:
    mesh_like = True

    def __init__(self, nX, nY):
        self.nX, self.nY = nX, nY
        self.nNodes = nX * nY

    def topo(self, src, dst):
        sx, sy = src % self.nX, src // self.nX
        dx, dy = dst % self.nX, dst // self.nX
        return ((sy == dy and BidirectionalTorus1D(self.nX).topo(sx, dx)) or
                (sx == dx and BidirectionalTorus1D(self.nY).topo(sy, dy)))


class TerminalRouter:
    def __init__(self, base):
        self.base = base
        self.nNodes = 2 * base.nNodes

    def isBase(self, n):
        return n >= self.base.nNodes

    def isTerminal(self, n):
        return n < self.base.nNodes

    def topo(self, src, dst):
        b = self.base.nNodes
        if self.isBase(src) and self.isBase(dst):
            return self.base.topo(src - b, dst - b)
        to_ingress = self.isBase(dst) and self.isTerminal(src)
        to_egress = self.isBase(src) and self.isTerminal(dst)
        same = smod(dst, b) == smod(src, b)
        return same and (to_ingress or to_egress)


class HierarchicalSubTopology:
    def __init__(self, src, dst, topo):
        self.src, self.dst, self.topo = src, dst, topo


class HierarchicalTopology:
    def __init__(self, base, children):
        self.base = base
        self.children = children
        self.nNodes = base.nNodes + sum(c.topo.nNodes for c in children)
        self.offsets = [base.nNodes]
        for c in children:
            self.offsets.append(self.offsets[-1] + c.topo.nNodes)

    def childId(self, node):
        for idx, o in enumerate(self.offsets[1:]):
            if o > node:
                return idx
        return -1

    def toChildNode(self, node):
        return node - self.offsets[self.childId(node)]

    def isBase(self, n):
        return n < self.base.nNodes

    def topo(self, src, dst):
        sb, db = self.isBase(src), self.isBase(dst)
        if sb and db:
            return self.base.topo(src, dst)
        if sb and not db:
            sub = self.children[self.childId(dst)]
            return sub.src == src and sub.dst == self.toChildNode(dst)
        if not sb and db:
            sub = self.children[self.childId(src)]
            return sub.src == dst and sub.dst == self.toChildNode(src)
        sid, did = self.childId(src), self.childId(dst)
        return sid == did and self.children[sid].topo.topo(self.toChildNode(src), self.toChildNode(dst))
