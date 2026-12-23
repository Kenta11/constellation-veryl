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
# Ported to Python from src/main/scala/test/Configs.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
import math
from topology import *
from routing import *


class UserVC:
    def __init__(self, bufferSize=1):
        self.bufferSize = bufferSize


class UserChannel:
    def __init__(self, vcs, srcSpeedup=1, destSpeedup=1, useOutputQueues=True, unifiedBuffer=True,
                 channelBuffer=0):
        self.vcs = vcs
        self.srcSpeedup = srcSpeedup
        self.destSpeedup = destSpeedup
        self.useOutputQueues = useOutputQueues
        self.unifiedBuffer = unifiedBuffer
        self.channelBuffer = channelBuffer


class UserRouter:
    def __init__(self, payloadBits=64, combineSAST=False, combineRCVA=False, coupleSAVA=False,
                 vcAllocator="RotatingSingleVCAllocator"):
        self.payloadBits = payloadBits
        self.combineSAST = combineSAST
        self.combineRCVA = combineRCVA
        self.coupleSAVA = coupleSAVA
        self.vcAllocator = vcAllocator


class FlowParams:
    def __init__(self, ingressId, egressId, vNetId, fifo=False):
        self.ingressId, self.egressId, self.vNetId, self.fifo = ingressId, egressId, vNetId, fifo


class NoCParams:
    def __init__(self, topology, channelParamGen, ingresses, egresses, flows, routingRelation,
                 routerParams=lambda i: UserRouter(), hasCtrl=False, ingressPayload=None, egressPayload=None):
        self.topology = topology
        self.channelParamGen = channelParamGen
        self.ingresses = ingresses
        self.egresses = egresses
        self.flows = flows
        self.routingRelation = routingRelation
        self.routerParams = routerParams
        self.hasCtrl = hasCtrl
        self.ingressPayload = ingressPayload or (lambda i: 64)
        self.egressPayload = egressPayload or (lambda i: 64)


def ch(n, b, **kw):
    return lambda a, c: UserChannel([UserVC(b) for _ in range(n)], **kw)


def tab(ns, nd, fifo=False):
    return [FlowParams(s, d, 0, fifo) for s in range(ns) for d in range(nd)]


def tree_ch(height, dAry):
    def gen(a, b):
        def level(i):
            return math.floor(math.log10(i + 1) / math.log10(dAry))
        mult = int(math.pow(2, height - max(level(a), level(b))))
        return UserChannel([UserVC(3) for _ in range(mult)], srcSpeedup=mult, destSpeedup=mult)
    return gen


def vnet_flows(ns, nd, mod, off):
    return [FlowParams(s, d, s % mod) for s in range(ns) for d in range(nd) if s % mod == (d + off) % mod]


PRIO = "PrioritizingSingleVCAllocator"
PIM = "PIMMultiVCAllocator"
ISLIP = "ISLIPMultiVCAllocator"

C = {}
C[0] = NoCParams(UnidirectionalLine(2), ch(3, 3), [0], [1], tab(1, 1), UnidirectionalLineRouting())
C[1] = NoCParams(UnidirectionalLine(2), ch(3, 3), [0], [1, 1], tab(1, 2), UnidirectionalLineRouting())
C[2] = NoCParams(UnidirectionalLine(2), ch(3, 3, channelBuffer=2), [0, 0], [1, 1], tab(2, 2, True),
                 UnidirectionalLineRouting())
C[3] = NoCParams(UnidirectionalLine(2), ch(3, 3), [0, 0], [1, 1, 1], tab(2, 3), UnidirectionalLineRouting())
C[4] = NoCParams(UnidirectionalLine(3, [(0, 2)]), ch(3, 3), [0, 0], [1] * 5, tab(2, 5), UnidirectionalLineRouting())
C[5] = NoCParams(UnidirectionalLine(3), ch(3, 3), [0, 1, 1], [1, 1, 2], tab(3, 3), UnidirectionalLineRouting())
C[6] = NoCParams(UnidirectionalLine(3), ch(4, 5), [0], [1], tab(1, 1), UnidirectionalLineRouting(),
                 routerParams=lambda i: UserRouter(coupleSAVA=True))
C[7] = NoCParams(UnidirectionalLine(2), ch(4, 5), [0], [1], tab(1, 1), UnidirectionalLineRouting(),
                 routerParams=lambda i: UserRouter(coupleSAVA=True), hasCtrl=True)
C[8] = NoCParams(UnidirectionalLine(7, [(0, 2), (2, 4), (4, 6)]), ch(4, 5), [0], [1] * 5, tab(1, 5),
                 UnidirectionalLineRouting(), routerParams=lambda i: UserRouter(vcAllocator=PRIO, coupleSAVA=True))
C[9] = NoCParams(BidirectionalLine(2), ch(3, 3), list(range(2)), list(range(2)), tab(2, 2), BidirectionalLineRouting())
C[10] = NoCParams(BidirectionalLine(3), ch(3, 3), list(range(2)), list(range(3)), tab(2, 3), BidirectionalLineRouting())
C[11] = NoCParams(BidirectionalLine(4), ch(3, 3), list(range(1, 3)), list(range(4)), tab(2, 4),
                  BidirectionalLineRouting())
C[12] = NoCParams(BidirectionalLine(4), ch(3, 3), [1, 1, 2, 2], [0, 0, 1, 1, 2, 2, 3, 3], tab(4, 8),
                  BidirectionalLineRouting())
C[13] = NoCParams(UnidirectionalTorus1D(2), ch(4, 5), [0], [1], tab(1, 1), UnidirectionalTorus1DDatelineRouting())
C[14] = NoCParams(UnidirectionalTorus1D(4), ch(4, 5), [0, 2], [1, 3], tab(2, 2, True),
                  UnidirectionalTorus1DDatelineRouting())
C[15] = NoCParams(UnidirectionalTorus1D(10), ch(4, 5), list(range(0, 10, 2)), list(range(1, 10, 2)), tab(5, 5),
                  UnidirectionalTorus1DDatelineRouting())
C[16] = NoCParams(UnidirectionalTorus1D(10), ch(4, 5), list(range(10)), list(range(10)), tab(10, 10),
                  UnidirectionalTorus1DDatelineRouting(), routerParams=lambda i: UserRouter(vcAllocator=PRIO))
C[17] = NoCParams(BidirectionalTorus1D(2), ch(4, 5), list(range(2)), list(range(2)), tab(2, 2),
                  BidirectionalTorus1DShortestRouting())
C[18] = NoCParams(BidirectionalTorus1D(4), ch(4, 5), list(range(0, 4, 2)), list(range(1, 4, 2)), tab(2, 2),
                  BidirectionalTorus1DShortestRouting())
C[19] = NoCParams(BidirectionalTorus1D(10), ch(4, 5), list(range(10)), list(range(10)), tab(10, 10),
                  BidirectionalTorus1DShortestRouting())
C[20] = NoCParams(BidirectionalTorus1D(10), ch(4, 5), list(range(10)), list(range(10)), tab(10, 10),
                  BidirectionalTorus1DRandomRouting())
C[21] = NoCParams(BidirectionalTorus1D(10), ch(4, 5, srcSpeedup=2, destSpeedup=2), [i % 10 for i in range(20)],
                  [i % 10 for i in range(20)], tab(20, 20), BidirectionalTorus1DRandomRouting())
C[22] = NoCParams(Butterfly(2, 2), ch(1, 5), [i % 2 for i in range(4)], [(i % 2) + 2 for i in range(4)], tab(4, 4),
                  ButterflyRouting())
C[23] = NoCParams(Butterfly(2, 3), ch(1, 5), [i % 4 for i in range(8)], [(i % 4) + 8 for i in range(8)], tab(8, 8),
                  ButterflyRouting())
C[24] = NoCParams(Butterfly(2, 4), ch(1, 5), [i % 8 for i in range(16)], [(i % 8) + 24 for i in range(16)],
                  tab(16, 16), ButterflyRouting())
C[25] = NoCParams(Butterfly(3, 2), ch(1, 5), [i % 3 for i in range(6)], [(i % 3) + 3 for i in range(6)], tab(6, 6),
                  ButterflyRouting())
C[26] = NoCParams(Butterfly(3, 3), ch(1, 5), [i % 9 for i in range(18)], [(i % 9) + 18 for i in range(18)],
                  tab(18, 18), ButterflyRouting())
C[27] = NoCParams(BidirectionalTree(3, 2), ch(1, 3), list(range(0, 6, 2)), list(range(1, 6, 2)), tab(3, 3),
                  BidirectionalTreeRouting())
C[28] = NoCParams(BidirectionalTree(3, 2), tree_ch(3, 2), list(range(6)), list(range(6)), tab(6, 6),
                  BidirectionalTreeRouting())
C[29] = NoCParams(BidirectionalTree(3, 3), tree_ch(3, 3), list(range(13, 40)), list(range(13, 40)), tab(27, 27),
                  BidirectionalTreeRouting())
C[30] = NoCParams(Mesh2D(3, 3), ch(4, 5), list(range(9)), list(range(9)), tab(9, 9), Mesh2DDimensionOrderedRouting())
C[31] = NoCParams(Mesh2D(3, 6), ch(4, 5), list(range(18)), list(range(18)), tab(18, 18, True),
                  Mesh2DDimensionOrderedRouting())
C[32] = NoCParams(Mesh2D(5, 5), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25),
                  Mesh2DDimensionOrderedRouting())
C[33] = NoCParams(Mesh2D(5, 5), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25),
                  Mesh2DDimensionOrderedRouting(firstDim=1))
C[34] = NoCParams(Mesh2D(5, 5), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(vcAllocator=PRIO))
C[35] = NoCParams(Mesh2D(5, 5), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(vcAllocator=PIM))
C[36] = NoCParams(Mesh2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9), Mesh2DEscapeRouting())
C[37] = NoCParams(Mesh2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(combineRCVA=True))
C[38] = NoCParams(Mesh2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(combineSAST=True))
C[39] = NoCParams(Mesh2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(combineSAST=True, combineRCVA=True))
C[40] = NoCParams(Mesh2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(vcAllocator=ISLIP))
C[41] = NoCParams(Mesh2D(4, 4), ch(2, 2), list(range(16)), list(range(16)), tab(16, 16), Mesh2DEscapeRouting())
C[42] = NoCParams(Mesh2D(4, 4), ch(2, 2, useOutputQueues=False), list(range(16)), list(range(16)), tab(16, 16),
                  Mesh2DEscapeRouting(), routerParams=lambda i: UserRouter(combineRCVA=True, combineSAST=True))
C[43] = NoCParams(Mesh2D(4, 4), ch(2, 2, destSpeedup=2), list(range(16)), list(range(16)), tab(16, 16),
                  Mesh2DEscapeRouting())
C[44] = NoCParams(Mesh2D(4, 4), ch(2, 2, srcSpeedup=2), list(range(16)), list(range(16)), tab(16, 16),
                  Mesh2DEscapeRouting())
C[45] = NoCParams(Mesh2D(4, 4), ch(2, 2, srcSpeedup=2, destSpeedup=2), list(range(16)), list(range(16)),
                  tab(16, 16), Mesh2DEscapeRouting())
C[46] = NoCParams(Mesh2D(5, 5), ch(1, 1), list(range(25)), list(range(25)), tab(25, 25),
                  Mesh2DDimensionOrderedRouting())
C[47] = NoCParams(Mesh2D(5, 5), ch(1, 1), list(range(25)), list(range(25)), tab(25, 25), Mesh2DWestFirstRouting())
C[48] = NoCParams(Mesh2D(5, 5), ch(1, 1), list(range(25)), list(range(25)), tab(25, 25), Mesh2DNorthLastRouting())
C[49] = NoCParams(Mesh2D(3, 3), ch(4, 3), list(range(9)), list(range(9)), vnet_flows(9, 9, 4, 2),
                  BlockingVirtualSubnetworksRouting(Mesh2DEscapeRouting(), 4, 1))
C[50] = NoCParams(Mesh2D(3, 3), ch(4, 3, useOutputQueues=False), list(range(9)), list(range(9)),
                  vnet_flows(9, 9, 4, 2), BlockingVirtualSubnetworksRouting(Mesh2DDimensionOrderedRouting(), 4, 1))
C[51] = NoCParams(Mesh2D(3, 3), ch(4, 3), list(range(9)), list(range(9)), vnet_flows(9, 9, 4, 2),
                  NonblockingVirtualSubnetworksRouting(Mesh2DEscapeRouting(), 4, 1))
C[52] = NoCParams(UnidirectionalTorus2D(3, 3), ch(2, 1), list(range(9)), list(range(9)), tab(9, 9),
                  DimensionOrderedUnidirectionalTorus2DDatelineRouting())
C[53] = NoCParams(UnidirectionalTorus2D(3, 3), ch(3, 4), list(range(9)), list(range(9)), tab(9, 9),
                  DimensionOrderedUnidirectionalTorus2DDatelineRouting())
C[54] = NoCParams(UnidirectionalTorus2D(5, 5), ch(4, 4, useOutputQueues=False), list(range(25)), list(range(25)),
                  tab(25, 25), DimensionOrderedUnidirectionalTorus2DDatelineRouting())
C[55] = NoCParams(BidirectionalTorus2D(3, 3), ch(2, 2), list(range(9)), list(range(9)), tab(9, 9),
                  DimensionOrderedBidirectionalTorus2DDatelineRouting())
C[56] = NoCParams(TerminalRouter(UnidirectionalLine(3)), ch(4, 4), [0, 1, 1], [1, 1, 2], tab(3, 3),
                  TerminalRouterRouting(AllLegalRouting()))
C[57] = NoCParams(TerminalRouter(BidirectionalLine(4)), ch(3, 3), [1, 1, 2, 2], [0, 0, 1, 1, 2, 2, 3, 3], tab(4, 8),
                  TerminalRouterRouting(BidirectionalLineRouting()))
C[58] = NoCParams(TerminalRouter(UnidirectionalTorus1D(6)), ch(4, 5), list(range(6)), list(range(6)), tab(6, 6),
                  TerminalRouterRouting(UnidirectionalTorus1DDatelineRouting()),
                  routerParams=lambda i: UserRouter(vcAllocator=PRIO))
C[59] = NoCParams(TerminalRouter(BidirectionalTorus1D(6)), ch(4, 5), [i % 6 for i in range(12)],
                  [i % 6 for i in range(12)], tab(12, 12), TerminalRouterRouting(BidirectionalTorus1DShortestRouting()))
C[60] = NoCParams(TerminalRouter(Mesh2D(5, 5)), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25),
                  TerminalRouterRouting(Mesh2DEscapeRouting()))
C[61] = NoCParams(TerminalRouter(Mesh2D(5, 5)), ch(4, 5), list(range(25)), list(range(25)), tab(25, 25, True),
                  TerminalRouterRouting(Mesh2DDimensionOrderedRouting()))
C[62] = NoCParams(TerminalRouter(Mesh2D(4, 4)), ch(4, 5), list(range(16)), list(range(16)), vnet_flows(16, 16, 3, 2),
                  BlockingVirtualSubnetworksRouting(TerminalRouterRouting(Mesh2DEscapeRouting()), 4))
C[63] = NoCParams(TerminalRouter(Mesh2D(4, 4)), ch(4, 5), list(range(4)), list(range(4, 16)), tab(4, 12),
                  TerminalRouterRouting(Mesh2DEscapeRouting()), routerParams=lambda i: UserRouter(coupleSAVA=True))
C[64] = NoCParams(TerminalRouter(Mesh2D(4, 4)), ch(4, 5, useOutputQueues=False), list(range(4)), list(range(4, 16)),
                  tab(4, 12), TerminalRouterRouting(Mesh2DEscapeRouting()),
                  routerParams=lambda i: UserRouter(coupleSAVA=True), hasCtrl=True)
C[65] = NoCParams(TerminalRouter(Mesh2D(4, 4)), ch(4, 5), list(range(16)), list(range(16)), tab(16, 16),
                  TerminalRouterRouting(Mesh2DEscapeRouting()), routerParams=lambda i: UserRouter(coupleSAVA=True),
                  hasCtrl=True)
C[66] = NoCParams(HierarchicalTopology(BidirectionalLine(4), [
    HierarchicalSubTopology(0, 1, BidirectionalLine(3)),
    HierarchicalSubTopology(3, 0, BidirectionalLine(2)),
    HierarchicalSubTopology(1, 1, BidirectionalLine(3)),
    HierarchicalSubTopology(1, 2, BidirectionalLine(4))]), ch(2, 5), list(range(16)), list(range(16)), tab(16, 16),
    HierarchicalRouting(BidirectionalLineRouting(), [BidirectionalLineRouting()] * 4))


def _hier67():
    return HierarchicalTopology(UnidirectionalTorus1D(5), [
        HierarchicalSubTopology(0, 1, Mesh2D(2, 3)),
        HierarchicalSubTopology(2, 4, Mesh2D(3, 2)),
        HierarchicalSubTopology(3, 2, BidirectionalLine(3)),
        HierarchicalSubTopology(4, 1, BidirectionalLine(3))])


def _hier67_routing():
    return HierarchicalRouting(UnidirectionalTorus1DDatelineRouting(), [
        Mesh2DEscapeRouting(), Mesh2DDimensionOrderedRouting(), BidirectionalLineRouting(), BidirectionalLineRouting()])


C[67] = NoCParams(_hier67(), ch(4, 5), list(range(23)), list(range(23)), tab(23, 23), _hier67_routing(),
                  routerParams=lambda i: UserRouter(vcAllocator=PRIO))
C[68] = NoCParams(TerminalRouter(_hier67()), ch(4, 5), list(range(23)), list(range(23)), tab(23, 23),
                  TerminalRouterRouting(_hier67_routing()), routerParams=lambda i: UserRouter(vcAllocator=PRIO))
C[69] = NoCParams(UnidirectionalLine(2), ch(4, 5), [0], [1], tab(1, 1), AllLegalRouting(),
                  routerParams=lambda i: UserRouter(payloadBits=32))
C[70] = NoCParams(Mesh2D(4, 4), ch(4, 5), list(range(16)), list(range(16)), tab(16, 16), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(payloadBits=16))
C[71] = NoCParams(UnidirectionalLine(5), ch(4, 5), [0], [4], tab(1, 1), AllLegalRouting(),
                  routerParams=lambda i: UserRouter(payloadBits={0: 36, 4: 36, 1: 12, 3: 12, 2: 24}[i]),
                  ingressPayload=lambda i: 72, egressPayload=lambda i: 72)
C[72] = NoCParams(Mesh2D(4, 4), ch(4, 5), list(range(16)), list(range(16)), tab(16, 16), Mesh2DEscapeRouting(),
                  routerParams=lambda i: UserRouter(payloadBits={0: 8, 1: 16, 2: 32, 3: 64}[i % 4]))
