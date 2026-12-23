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
# Ported to Python from src/main/scala/routing/RoutingRelations.scala and src/main/scala/routing/Types.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
from collections import namedtuple
from topology import sdiv, smod, UnidirectionalTorus1D, BidirectionalTorus1D

CRI = namedtuple("CRI", "src dst vc n_vc")
Flow = namedtuple("Flow", "ingressId egressId vNetId ingressNode ingressNodeId egressNode egressNodeId fifo")


def is_ingress(c):
    return c.src == -1


def is_egress(c):
    return c.dst == -1


class RoutingRelation:
    def __init__(self, topo):
        self.topo = topo
        self._memo = {}

    def __call__(self, srcC, nxtC, flow):
        assert srcC.dst == nxtC.src
        key = (srcC, nxtC, flow)
        if key not in self._memo:
            self._memo[key] = bool(self.rel(srcC, nxtC, flow))
        return self._memo[key]

    def isEscape(self, c, vNetId):
        return True

    def getNPrios(self, c):
        return 1

    def getPrio(self, srcC, nxtC, flow):
        return 0


def EscapeChannelRouting(escapeRouter, normalRouter, nEscapeChannels=1):
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.escape = escapeRouter(topo)
                self.normal = normalRouter(topo)

            def rel(self, srcC, nxtC, flow):
                n = nEscapeChannels
                if srcC.src == -1:
                    if nxtC.vc >= n:
                        return self.normal(srcC, nxtC._replace(vc=nxtC.vc - n, n_vc=nxtC.n_vc - n), flow)
                    return self.escape(srcC, nxtC._replace(n_vc=n), flow)
                elif nxtC.vc < n:
                    return self.escape(srcC, nxtC._replace(n_vc=n), flow)
                elif srcC.vc >= n and nxtC.vc >= n:
                    return self.normal(srcC._replace(vc=srcC.vc - n, n_vc=srcC.n_vc - n),
                                       nxtC._replace(vc=nxtC.vc - n, n_vc=nxtC.n_vc - n), flow)
                return False

            def isEscape(self, c, v):
                return is_ingress(c) or is_egress(c) or c.vc < nEscapeChannels

            def getNPrios(self, c):
                return self.escape.getNPrios(c) + self.normal.getNPrios(c)

            def getPrio(self, src, a, flow):
                n = nEscapeChannels
                aEscape = self.isEscape(a, flow.vNetId)
                if is_ingress(src):
                    nSrc = src
                elif self.isEscape(src, flow.vNetId):
                    nSrc = src._replace(n_vc=n)
                else:
                    nSrc = src._replace(vc=src.vc - n, n_vc=src.n_vc - n)
                if aEscape:
                    return self.escape.getPrio(nSrc, a._replace(n_vc=n), flow) + self.normal.getNPrios(src)
                return self.normal.getPrio(nSrc, a._replace(vc=a.vc - n, n_vc=a.n_vc - n), flow)
        return R()
    return make


def AllLegalRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                return True
        return R(topo)
    return make


def UnidirectionalLineRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                return n.dst <= f.egressNode

            def getNPrios(self, c):
                return 4

            def getPrio(self, src, a, f):
                return max(src.dst - a.dst + self.getNPrios(src), 0)
        return R(topo)
    return make


def BidirectionalLineRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                if n.src < n.dst:
                    return f.egressNode >= n.dst
                return f.egressNode <= n.dst
        return R(topo)
    return make


def UnidirectionalTorus1DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                if s.src == -1:
                    return n.vc != 0
                elif s.vc == 0:
                    return n.vc == 0
                elif n.src == topo.nNodes - 1:
                    return n.vc < s.vc
                return n.vc <= s.vc and (n.vc != 0 or f.egressNode > n.src)

            def getNPrios(self, c):
                return 2

            def getPrio(self, src, nxt, f):
                return 1 if (nxt.vc == 0 or nxt.vc == 1) else 0

            def isEscape(self, c, v):
                return is_ingress(c) or is_egress(c) or c.vc < 2
        return R(topo)
    return make


def BidirectionalTorus1DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                N = topo.nNodes
                if s.src == -1:
                    return n.vc != 0
                elif s.vc == 0:
                    return n.vc == 0
                elif smod(n.dst + N - n.src, N) == 1:
                    if n.src == N - 1:
                        return n.vc < s.vc
                    return n.vc <= s.vc and (n.vc != 0 or f.egressNode > n.src)
                elif smod(n.src + N - n.dst, N) == 1:
                    if n.src == 0:
                        return n.vc < s.vc
                    return n.vc <= s.vc and (n.vc != 0 or f.egressNode < n.src)
                return False
        return R(topo)
    return make


def BidirectionalTorus1DShortestRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = BidirectionalTorus1DDatelineRouting()(topo)

            def rel(self, s, n, f):
                N = topo.nNodes
                cw = smod(f.egressNode + N - n.src, N)
                ccw = smod(n.src + N - f.egressNode, N)
                if cw < ccw:
                    sel = smod(n.dst + N - n.src, N) == 1
                elif cw > ccw:
                    sel = smod(n.src + N - n.dst, N) == 1
                else:
                    sel = True
                return sel and self.base(s, n, f)
        return R()
    return make


def BidirectionalTorus1DRandomRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = BidirectionalTorus1DDatelineRouting()(topo)

            def rel(self, s, n, f):
                N = topo.nNodes
                if s.src == -1:
                    sel = True
                elif smod(n.src + N - s.src, N) == 1:
                    sel = smod(n.dst + N - n.src, N) == 1
                else:
                    sel = smod(n.src + N - n.dst, N) == 1
                return sel and self.base(s, n, f)
        return R()
    return make


def ButterflyRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                h = topo.height
                nxtX, nxtY = n.dst // h, n.dst % h
                nodeX, nodeY = n.src // h, n.src % h
                dstX, dstY = f.egressNode // h, f.egressNode % h
                if dstX <= nodeX:
                    return False
                elif nodeX == topo.nFly - 1:
                    return True
                l = [[i] for i in range(h)]
                for i in reversed(range(nxtX, topo.nFly - 1)):
                    nl = []
                    for sidx in range(h):
                        acc = []
                        for (a, d) in topo.channels[i]:
                            if a == sidx:
                                acc.extend(l[d])
                        nl.append(acc)
                    l = nl
                return (f.egressNode % h) in l[nxtY]
        return R(topo)
    return make


def BidirectionalTreeRouting():
    def make(topo):
        class R(RoutingRelation):
            def isAncestor(self, src, dst):
                if src == dst:
                    return True
                elif src > dst:
                    return False
                d = topo.dAry
                return any(self.isAncestor(c, dst) for c in range(d * src + 1, d * src + d + 1))

            def rel(self, s, n, f):
                if self.isAncestor(n.src, f.egressNode):
                    return self.isAncestor(n.dst, f.egressNode) and n.dst >= n.src
                return self.isAncestor(n.dst, n.src)
        return R(topo)
    return make


def _xy(topo, node):
    return smod(node, topo.nX), sdiv(node, topo.nX)


def Mesh2DDimensionOrderedRouting(firstDim=0):
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                if firstDim == 0:
                    if dstX != nodeX:
                        return (dstX >= nxtX if nodeX < nxtX else dstX <= nxtX) and nxtY == nodeY
                    return (dstY >= nxtY if nodeY < nxtY else dstY <= nxtY) and nxtX == nodeX
                if dstY != nodeY:
                    return (dstY >= nxtY if nodeY < nxtY else dstY <= nxtY) and nxtX == nodeX
                return (dstX >= nxtX if nodeX < nxtX else dstX <= nxtX) and nxtY == nodeY
        return R(topo)
    return make


def Mesh2DMinimalRouting():
    def make(topo):
        class R(RoutingRelation):
            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                if nodeX < nxtX:
                    xR = dstX >= nxtX
                elif nodeX > nxtX:
                    xR = dstX <= nxtX
                else:
                    xR = nodeX == nxtX
                if nodeY < nxtY:
                    yR = dstY >= nxtY
                elif nodeY > nxtY:
                    yR = dstY <= nxtY
                else:
                    yR = nodeY == nxtY
                return xR and yR
        return R(topo)
    return make


def Mesh2DWestFirstRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = Mesh2DMinimalRouting()(topo)

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                if dstX < nodeX:
                    return nxtX == nodeX - 1
                return self.base(s, n, f)
        return R()
    return make


def Mesh2DNorthLastRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = Mesh2DMinimalRouting()(topo)

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                minimal = self.base(s, n, f)
                if dstY > nodeY and dstX != nodeX:
                    return minimal and nxtY != nodeY + 1
                elif dstY > nodeY:
                    return nxtY == nodeY + 1
                return minimal
        return R()
    return make


def Mesh2DEscapeRouting():
    return EscapeChannelRouting(Mesh2DDimensionOrderedRouting(), Mesh2DMinimalRouting())


def UnidirectionalTorus2DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.baseX = UnidirectionalTorus1DDatelineRouting()(UnidirectionalTorus1D(topo.nX))
                self.baseY = UnidirectionalTorus1DDatelineRouting()(UnidirectionalTorus1D(topo.nY))

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                srcX, srcY = _xy(topo, s.src)
                turn = nxtX != srcX and nxtY != srcY
                if s.src == -1 or turn:
                    return n.vc != 0
                elif srcX == nxtX:
                    return self.baseY(s._replace(src=srcY, dst=nodeY), n._replace(src=nodeY, dst=nxtY),
                                      f._replace(egressNode=dstY))
                elif srcY == nxtY:
                    return self.baseX(s._replace(src=srcX, dst=nodeX), n._replace(src=nodeX, dst=nxtX),
                                      f._replace(egressNode=dstX))
                return False

            def isEscape(self, c, v):
                return is_ingress(c) or is_egress(c) or c.vc < 2
        return R()
    return make


def BidirectionalTorus2DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.baseX = UnidirectionalTorus1DDatelineRouting()(UnidirectionalTorus1D(topo.nX))
                self.baseY = UnidirectionalTorus1DDatelineRouting()(UnidirectionalTorus1D(topo.nY))

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                srcX, srcY = _xy(topo, s.src)
                if s.src == -1:
                    return n.vc != 0
                elif nodeX == nxtX:
                    return self.baseY(s._replace(src=srcY, dst=nodeY), n._replace(src=nodeY, dst=nxtY),
                                      f._replace(egressNode=dstY))
                elif nodeY == nxtY:
                    return self.baseX(s._replace(src=srcX, dst=nodeX), n._replace(src=nodeX, dst=nxtX),
                                      f._replace(egressNode=dstX))
                return False
        return R()
    return make


def DimensionOrderedUnidirectionalTorus2DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = UnidirectionalTorus2DDatelineRouting()(topo)

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                sel = (nxtY == nodeY) if dstX != nodeX else (nxtX == nodeX)
                return self.base(s, n, f) and sel
        return R()
    return make


def DimensionOrderedBidirectionalTorus2DDatelineRouting():
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.baseX = BidirectionalTorus1DShortestRouting()(BidirectionalTorus1D(topo.nX))
                self.baseY = BidirectionalTorus1DShortestRouting()(BidirectionalTorus1D(topo.nY))
                self.base = BidirectionalTorus2DDatelineRouting()(topo)

            def rel(self, s, n, f):
                nxtX, nxtY = _xy(topo, n.dst)
                nodeX, nodeY = _xy(topo, n.src)
                dstX, dstY = _xy(topo, f.egressNode)
                srcX, srcY = _xy(topo, s.src)
                xdir = self.baseX(s._replace(src=-1 if s.src == -1 else srcX, dst=nodeX),
                                  n._replace(src=nodeX, dst=nxtX), f._replace(egressNode=dstX)) and nxtX != nodeX
                ydir = self.baseY(s._replace(src=-1 if s.src == -1 else srcY, dst=nodeY),
                                  n._replace(src=nodeY, dst=nxtY), f._replace(egressNode=dstY)) and nxtY != nodeY
                sel = xdir if dstX != nodeX else ydir
                return sel and self.base(s, n, f)
        return R()
    return make


def TerminalRouterRouting(baseRouting):
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = baseRouting(topo.base)

            def rel(self, s, n, f):
                b = topo.base.nNodes
                if is_ingress(s) and topo.isBase(n.dst):
                    return True
                elif n.dst == f.egressNode:
                    return True
                elif topo.isBase(n.src) and topo.isBase(n.dst) and smod(n.src, b) != smod(f.egressNode, b):
                    if topo.isTerminal(s.src):
                        return self.base(s._replace(src=-1, dst=smod(s.dst, b), vc=0, n_vc=1),
                                         n._replace(src=smod(n.src, b), dst=smod(n.dst, b)),
                                         f._replace(egressNode=smod(f.egressNode, b)))
                    return self.base(s._replace(src=smod(s.src, b), dst=smod(s.dst, b)),
                                     n._replace(src=smod(n.src, b), dst=smod(n.dst, b)),
                                     f._replace(egressNode=smod(f.egressNode, b)))
                return False

            def getNPrios(self, c):
                b = topo.base.nNodes
                if topo.isBase(c.dst) and topo.isBase(c.src):
                    return self.base.getNPrios(c._replace(src=smod(c.src, b), dst=smod(c.dst, b)))
                return 1

            def getPrio(self, s, n, f):
                b = topo.base.nNodes
                if topo.isBase(s.dst) and topo.isBase(n.dst):
                    if topo.isTerminal(s.src):
                        return self.base.getPrio(s._replace(src=-1, dst=smod(s.dst, b), vc=0, n_vc=1),
                                                 n._replace(src=smod(n.src, b), dst=smod(n.dst, b)),
                                                 f._replace(egressNode=smod(f.egressNode, b)))
                    return self.base.getPrio(s._replace(src=smod(s.src, b), dst=smod(s.dst, b)),
                                             n._replace(src=smod(n.src, b), dst=smod(n.dst, b)),
                                             f._replace(egressNode=smod(f.egressNode, b)))
                return 0

            def isEscape(self, c, v):
                b = topo.base.nNodes
                return (not topo.isBase(c.src)) or (not topo.isBase(c.dst)) or self.base.isEscape(
                    c._replace(src=smod(c.src, b), dst=smod(c.dst, b)), v)
        return R()
    return make


def NonblockingVirtualSubnetworksRouting(f, n, nDedicatedChannels):
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = f(topo)

            def trueVIdToVirtualVId(self, vId):
                if vId < n * nDedicatedChannels:
                    return vId % nDedicatedChannels
                return nDedicatedChannels + vId - n * nDedicatedChannels

            def lower(self, c):
                return c._replace(vc=self.trueVIdToVirtualVId(c.vc),
                                  n_vc=1 if is_ingress(c) else c.n_vc - n * nDedicatedChannels + nDedicatedChannels)

            def rel(self, s, nx, fl):
                able = nx.vc >= n * nDedicatedChannels or sdiv(nx.vc, nDedicatedChannels) == fl.vNetId
                return able and self.base(self.lower(s), self.lower(nx), fl._replace(vNetId=0))

            def isEscape(self, c, v):
                return self.base.isEscape(self.lower(c), 0)
        return R()
    return make


def BlockingVirtualSubnetworksRouting(f, n, nDedicated=1):
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = f(topo)

            def rel(self, s, nx, fl):
                lN = nx.vc - fl.vNetId * nDedicated
                lS = s.vc - fl.vNetId * nDedicated
                if is_ingress(s) and lN >= 0:
                    return self.base(s, nx._replace(n_vc=nx.n_vc - fl.vNetId * nDedicated, vc=lN),
                                     fl._replace(vNetId=0))
                elif lN < 0 or lS < 0:
                    return False
                return self.base(s._replace(n_vc=s.n_vc - fl.vNetId * nDedicated, vc=lS),
                                 nx._replace(n_vc=nx.n_vc - fl.vNetId * nDedicated, vc=lN),
                                 fl._replace(vNetId=0))

            def isEscape(self, c, v):
                return c.vc >= v * nDedicated and self.base.isEscape(
                    c._replace(vc=c.vc - v * nDedicated, n_vc=c.n_vc - v * nDedicated), 0)
        return R()
    return make


def HierarchicalRouting(baseRouting, childRouting):
    def make(topo):
        class R(RoutingRelation):
            def __init__(self):
                super().__init__(topo)
                self.base = baseRouting(topo.base)
                self.children = [l(r.topo) for l, r in zip(childRouting, topo.children)]

            def copyChannel(self, c, o):
                nSrc = -1 if c.src < topo.base.nNodes else c.src - o
                nDst = -1 if c.dst == -1 else c.dst - o
                assert nSrc >= -1 and nDst >= -1
                return c._replace(src=nSrc, dst=nDst)

            def rel(self, s, n, f):
                B = topo.base.nNodes
                thisBase = topo.isBase(s.dst)
                flowBase = topo.isBase(f.egressNode)
                nextBase = topo.isBase(n.dst)
                key = (thisBase, flowBase, nextBase)
                if key == (True, True, True):
                    return self.base(s._replace(src=-1 if s.src >= B else s.src), n, f)
                if key == (True, True, False):
                    return False
                if key == (True, False, True):
                    src = topo.children[topo.childId(f.egressNode)].src
                    atDst = src == s.dst
                    return (not atDst) and self.base(s._replace(src=-1 if s.src >= B else s.src), n,
                                                     f._replace(egressNode=src))
                if key == (True, False, False):
                    return topo.childId(n.dst) == topo.childId(f.egressNode)
                if key == (False, True, True):
                    return True
                if key == (False, True, False):
                    i = topo.childId(s.dst)
                    return self.children[i](self.copyChannel(s, topo.offsets[i]), self.copyChannel(n, topo.offsets[i]),
                                            f._replace(egressNode=topo.children[i].dst)) and \
                        topo.children[i].dst != s.dst - topo.offsets[i]
                if key == (False, False, True):
                    return topo.childId(s.dst) != topo.childId(f.egressNode)
                fid = topo.childId(f.egressNode)
                sid = topo.childId(s.dst)
                fdst = f.egressNode - topo.offsets[sid] if fid == sid else topo.children[sid].dst
                at_exit = fid != sid and (s.dst - topo.offsets[sid] == topo.children[sid].dst)
                return self.children[sid](self.copyChannel(s, topo.offsets[sid]), self.copyChannel(n, topo.offsets[sid]),
                                          f._replace(egressNode=fdst)) and not at_exit

            def getNPrios(self, c):
                B = topo.base.nNodes
                if topo.isBase(c.dst) and topo.isBase(c.src):
                    return self.base.getNPrios(c)
                elif topo.childId(c.src) == topo.childId(c.dst) and not is_egress(c):
                    return self.children[topo.childId(c.src)].getNPrios(c._replace(src=-1 if c.src >= B else c.src))
                return 1

            def getPrio(self, s, n, f):
                B = topo.base.nNodes
                thisBase = topo.isBase(s.dst)
                nextBase = topo.isBase(n.dst)
                i = topo.childId(s.dst)
                if thisBase and nextBase:
                    return self.base.getPrio(s._replace(src=-1 if s.src >= B else s.src), n,
                                             f._replace(egressNode=topo.children[topo.childId(f.egressNode)].src))
                if (not thisBase) and (not nextBase):
                    if topo.childId(s.dst) == topo.childId(n.dst):
                        return self.children[i].getPrio(self.copyChannel(s, topo.offsets[i]),
                                                        self.copyChannel(n, topo.offsets[i]),
                                                        f._replace(egressNode=topo.children[i].dst))
                    return 0
                return 0

            def isEscape(self, c, v):
                sb, db = topo.isBase(c.src), topo.isBase(c.dst)
                if sb and db:
                    return self.base.isEscape(c, v)
                if sb != db:
                    return True
                sid = topo.childId(c.dst)
                return self.children[sid].isEscape(self.copyChannel(c, topo.offsets[sid]), v)
        return R()
    return make
