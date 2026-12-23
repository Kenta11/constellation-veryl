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
# Ported to Python from src/main/scala/noc/Parameters.scala and src/main/scala/channel/Parameters.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
from routing import CRI, Flow


def log2ceil(x):
    return 0 if x <= 1 else (x - 1).bit_length()


def log2up(x):
    return max(1, log2ceil(x))


class Channel:
    def __init__(self, src, dst, payloadBits, user):
        self.srcId, self.destId = src, dst
        self.payloadBits = payloadBits
        self.user = user
        self.nVC = len(user.vcs)
        self.bufferSizes = [v.bufferSize for v in user.vcs]
        self.srcSpeedup = user.srcSpeedup
        self.destSpeedup = user.destSpeedup
        self.cris = [CRI(src, dst, v, self.nVC) for v in range(self.nVC)]
        self.vcFlows = [set() for _ in range(self.nVC)]

    @property
    def possibleFlows(self):
        s = set()
        for f in self.vcFlows:
            s |= f
        return s


class Ingress:
    def __init__(self, ingressId, destId, payloadBits, flows):
        self.ingressId, self.destId, self.payloadBits = ingressId, destId, payloadBits
        self.possibleFlows = set(f for f in flows if f.ingressId == ingressId)
        vnets = set(f.vNetId for f in self.possibleFlows)
        assert len(vnets) <= 1
        self.vNetId = min(vnets) if vnets else 0
        self.cris = [CRI(-1, destId, 0, 1)]
        self.nVC = 1


class Egress:
    def __init__(self, egressId, srcId, payloadBits, flows):
        self.egressId, self.srcId, self.payloadBits = egressId, srcId, payloadBits
        self.possibleFlows = set(f for f in flows if f.egressId == egressId)
        self.cris = [CRI(srcId, -1, 0, 1)]
        self.nVC = 1


class NoC:
    def __init__(self, p):
        self.p = p
        topo = p.topology
        n = topo.nNodes
        self.nNodes = n
        self.nVirtualNetworks = max(f.vNetId for f in p.flows) + 1
        chans = []
        for i in range(n):
            for j in range(n):
                if topo.topo(i, j):
                    chans.append(Channel(i, j, p.routerParams(j).payloadBits, p.channelParamGen(i, j)))
        flows = []
        for f in p.flows:
            inode = p.ingresses[f.ingressId]
            enode = p.egresses[f.egressId]
            flows.append(Flow(f.ingressId, f.egressId, f.vNetId, inode,
                              sum(1 for d in p.ingresses[:f.ingressId] if d == inode), enode,
                              sum(1 for d in p.egresses[:f.egressId] if d == enode), f.fifo))
        self.flows = flows
        self.ingresses = [Ingress(i, d, p.ingressPayload(i), flows) for i, d in enumerate(p.ingresses)]
        self.egresses = [Egress(e, s, p.egressPayload(e), flows) for e, s in enumerate(p.egresses)]
        self.rel = p.routingRelation(topo)
        nxt = {i: [c for c in chans if c.srcId == i] for i in range(n)}
        pmap = {}
        for v in range(self.nVirtualNetworks):
            for iP in self.ingresses:
                if iP.vNetId != v:
                    continue
                for flow in iP.possibleFlows:
                    seen = set()
                    work = [iP.cris[0]]
                    while work:
                        head = work.pop()
                        if head in seen:
                            continue
                        seen.add(head)
                        if head.dst == flow.egressNode:
                            continue
                        nexts = [cI for c in nxt[head.dst] for cI in c.cris if self.rel(head, cI, flow)]
                        if not nexts:
                            raise RuntimeError("Failed to route %s at %s" % (flow, head))
                        work.extend(nexts)
                    for k in seen:
                        pmap.setdefault(k, set()).add(flow)
        for c in chans:
            for v in range(c.nVC):
                c.vcFlows[v] = set(pmap.get(c.cris[v], set()))
        self.channels = [c for c in chans if c.possibleFlows]
        self.routers = {}
        for i in range(n):
            rp = p.routerParams(i)
            r = Router(self, i, rp)
            if r.inParams or r.ingressParams:
                if r.outParams or r.egressParams:
                    self.routers[i] = r
        self.nodeIdBits = log2ceil(n)
        self.vNetBits = log2ceil(self.nVirtualNetworks)
        self.maxIngressesAtNode = max(sum(1 for d in p.ingresses if d == i) for i in range(n))
        self.maxEgressesAtNode = max(sum(1 for d in p.egresses if d == i) for i in range(n))
        self.ingressIdBits = log2up(len(p.ingresses))
        self.egressIdBits = log2up(len(p.egresses))
        self.virtualChannelBits = log2up(max([c.nVC for c in self.channels] + [0]))
        self.VNET_W = max(1, self.vNetBits)
        self.NODE_W = max(1, self.nodeIdBits)
        self.INID_W = max(1, log2ceil(self.maxIngressesAtNode))
        self.EGID_W = max(1, log2ceil(self.maxEgressesAtNode))
        self.FLOW_W = self.VNET_W + 2 * self.NODE_W + self.INID_W + self.EGID_W

    def flow_literal(self, f):
        v = f.vNetId
        v = (v << self.NODE_W) | f.ingressNode
        v = (v << self.INID_W) | f.ingressNodeId
        v = (v << self.NODE_W) | f.egressNode
        v = (v << self.EGID_W) | f.egressNodeId
        return v


class Router:
    def __init__(self, noc, i, user):
        self.nodeId = i
        self.user = user
        self.inParams = [c for c in noc.channels if c.destId == i]
        self.outParams = [c for c in noc.channels if c.srcId == i]
        self.ingressParams = [g for g in noc.ingresses if g.destId == i]
        self.egressParams = [e for e in noc.egresses if e.srcId == i]
        self.allIn = self.inParams + self.ingressParams
        self.allOut = self.outParams + self.egressParams
