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
# Ported to Python from src/main/scala/noc/NoC.scala and src/main/scala/router/*.scala at c1b42cd0c7c7d6e4fc1ed9bf1f86fbd3b31ac510.
from elaborate import NoC, log2up

VCA_TYPES = {
    "RotatingSingleVCAllocator": 0,
    "PrioritizingSingleVCAllocator": 1,
    "ISLIPMultiVCAllocator": 2,
    "PIMMultiVCAllocator": 3,
}


def arr(vals, w):
    vals = [int(v) for v in vals]
    if not vals:
        vals = [0]
    v = 0
    for i, x in enumerate(vals):
        assert 0 <= x < (1 << w), (x, w)
        v |= x << (i * w)
    return "%d'h%x" % (len(vals) * w, v)


def flags(vals):
    return arr([1 if v else 0 for v in vals], 1)


def offsets(sizes):
    o, out = 0, []
    for s in sizes:
        out.append(o)
        o += s
    return out


class RouterGen:
    def __init__(self, noc, r):
        self.noc, self.r = noc, r
        rel = noc.rel
        u = r.user
        nIn, nOut = len(r.inParams), len(r.outParams)
        self.in_vc_off = offsets([c.nVC for c in r.allIn])
        self.out_vc_off = offsets([c.nVC for c in r.allOut])
        self.in_port_lane_off = offsets([c.srcSpeedup for c in r.inParams])
        self.out_port_lane_off = offsets([c.srcSpeedup for c in r.outParams])
        self.in_ch_vc_off = offsets([c.nVC for c in r.inParams])
        self.out_ch_vc_off = offsets([c.nVC for c in r.outParams])
        totIn = sum(c.nVC for c in r.allIn)
        totOut = sum(c.nVC for c in r.allOut)
        self.TOT_OUT_VC = totOut

        allow = []
        for i, c in enumerate(r.allIn):
            for v in range(c.nVC):
                row = (1 << totOut) - 1
                if i < nIn and c.vcFlows[v]:
                    for o, oc in enumerate(r.outParams):
                        for ov in range(oc.nVC):
                            ok = any(rel(c.cris[v], oc.cris[ov], f) for f in c.vcFlows[v])
                            if not ok:
                                row &= ~(1 << (self.out_vc_off[o] + ov))
                allow.append(row)

        def vc_trav(c, v, i):
            return bool(c.vcFlows[v]) if i < nIn else bool(c.possibleFlows)

        igf = []
        for k, g in enumerate(r.ingressParams):
            for f in sorted(g.possibleFlows, key=lambda f: f.egressId):
                igf.append((k, f.egressId, f.egressNode, f.egressNodeId))
        egf = []
        for k, e in enumerate(r.egressParams):
            for f in sorted(e.possibleFlows, key=lambda f: f.ingressId):
                egf.append((k, f.ingressNode, f.ingressNodeId, f.ingressId))

        rt = []
        if nOut > 0:
            for i, c in enumerate(r.allIn):
                for pI in sorted(c.possibleFlows):
                    for cI in c.cris:
                        bits = 0
                        for o, oc in enumerate(r.outParams):
                            for ov in range(oc.nVC):
                                if rel(cI, oc.cris[ov], pI):
                                    bits |= 1 << (self.out_vc_off[o] + ov)
                        if bits:
                            rt.append((i, cI.vc, noc.flow_literal(pI), bits))

        vca = VCA_TYPES[u.vcAllocator]
        nprios = 1
        prio = [0] * totOut
        if vca == 1:
            cris = [cI for c in r.allOut + r.allIn for cI in c.cris]
            nprios = max(rel.getNPrios(c) for c in cris)
            for o, oc in enumerate(r.allOut):
                for j in range(oc.nVC):
                    vals = set()
                    for m, ic in enumerate(r.allIn):
                        for n in range(ic.nVC):
                            fl = ic.vcFlows[n] if m < nIn else ic.possibleFlows
                            for f in fl:
                                if o >= nOut:
                                    vals.add(0)
                                else:
                                    vals.add(rel.getPrio(ic.cris[n], oc.cris[j], f))
                    if len(vals) > 1:
                        raise NotImplementedError("non-constant VC allocation priority at router %d" % r.nodeId)
                    pv = vals.pop() if vals else 0
                    assert 0 <= pv < nprios
                    prio[self.out_vc_off[o] + j] = pv

        def ch_attr(c, i, attr, default):
            return getattr(c, attr) if i < nIn else default

        P = []
        P.append(("NODE_ID", str(r.nodeId)))
        P.append(("N_IN", str(nIn)))
        P.append(("N_INGRESS", str(len(r.ingressParams))))
        P.append(("N_OUT", str(nOut)))
        P.append(("N_EGRESS", str(len(r.egressParams))))
        P.append(("PAYLOAD_W", str(u.payloadBits)))
        P.append(("VC_BITS", str(noc.virtualChannelBits)))
        P.append(("VNET_W", str(noc.VNET_W)))
        P.append(("NODE_W", str(noc.NODE_W)))
        P.append(("INID_W", str(noc.INID_W)))
        P.append(("EGID_W", str(noc.EGID_W)))
        P.append(("INGRESS_ID_W", str(noc.ingressIdBits)))
        P.append(("EGRESS_ID_W", str(noc.egressIdBits)))
        P.append(("COMBINE_RCVA", "1'b%d" % int(u.combineRCVA)))
        P.append(("COMBINE_SAST", "1'b%d" % int(u.combineSAST)))
        P.append(("COUPLE_SAVA", "1'b%d" % int(u.coupleSAVA)))
        P.append(("HAS_CTRL", "1'b%d" % int(noc.p.hasCtrl)))
        P.append(("VCA_TYPE", str(vca)))
        P.append(("NPRIOS", str(nprios)))
        P.append(("TOT_IN_VC", str(totIn)))
        P.append(("TOT_OUT_VC", str(totOut)))
        P.append(("IN_PORT_LANES", str(sum(c.srcSpeedup for c in r.inParams))))
        P.append(("IN_CH_VC", str(sum(c.nVC for c in r.inParams))))
        P.append(("OUT_PORT_LANES", str(sum(c.srcSpeedup for c in r.outParams))))
        P.append(("OUT_CH_VC", str(sum(c.nVC for c in r.outParams))))
        P.append(("IN_NVC", arr([c.nVC for c in r.allIn], 8)))
        P.append(("IN_SRC_SPEEDUP", arr([ch_attr(c, i, "srcSpeedup", 1) for i, c in enumerate(r.allIn)], 8)))
        P.append(("IN_DEST_SPEEDUP", arr([ch_attr(c, i, "destSpeedup", 1) for i, c in enumerate(r.allIn)], 8)))
        P.append(("IN_USE_OQ", flags([c.user.useOutputQueues if i < nIn else 1 for i, c in enumerate(r.allIn)])))
        P.append(("IN_UNIFIED", flags([c.user.unifiedBuffer if i < nIn else 1 for i, c in enumerate(r.allIn)])))
        P.append(("IN_ANY_FIFO", flags([any(f.fifo for f in c.possibleFlows) if i < nIn else 0
                                        for i, c in enumerate(r.allIn)])))
        P.append(("IN_VC_BUF", arr([c.bufferSizes[v] if i < nIn else 1
                                    for i, c in enumerate(r.allIn) for v in range(c.nVC)], 8)))
        P.append(("IN_VC_TRAV", flags([vc_trav(c, v, i) for i, c in enumerate(r.allIn) for v in range(c.nVC)])))
        P.append(("IN_VC_ALLOW", arr(allow, totOut)))
        P.append(("OUT_NVC", arr([c.nVC for c in r.allOut], 8)))
        P.append(("OUT_SRC_SPEEDUP", arr([c.srcSpeedup if o < nOut else 1 for o, c in enumerate(r.allOut)], 8)))
        P.append(("OUT_VC_BUF", arr([c.bufferSizes[v] if o < nOut else 1
                                     for o, c in enumerate(r.allOut) for v in range(c.nVC)], 8)))
        P.append(("OUT_VC_TRAV", flags([bool(c.vcFlows[v]) if o < nOut else bool(c.possibleFlows)
                                        for o, c in enumerate(r.allOut) for v in range(c.nVC)])))
        P.append(("INGRESS_VNET", arr([g.vNetId for g in r.ingressParams], 32)))
        P.append(("EGRESS_IDS", arr([e.egressId for e in r.egressParams], 32)))
        P.append(("IGF_N", str(len(igf))))
        P.append(("IGF_UNIT", arr([x[0] for x in igf], 32)))
        P.append(("IGF_EGRESS_ID", arr([x[1] for x in igf], 32)))
        P.append(("IGF_EG_NODE", arr([x[2] for x in igf], 32)))
        P.append(("IGF_EG_NODE_ID", arr([x[3] for x in igf], 32)))
        P.append(("EGF_N", str(len(egf))))
        P.append(("EGF_UNIT", arr([x[0] for x in egf], 32)))
        P.append(("EGF_IN_NODE", arr([x[1] for x in egf], 32)))
        P.append(("EGF_IN_NODE_ID", arr([x[2] for x in egf], 32)))
        P.append(("EGF_INGRESS_ID", arr([x[3] for x in egf], 32)))
        P.append(("RT_N", str(len(rt))))
        P.append(("RT_IN", arr([x[0] for x in rt], 8)))
        P.append(("RT_VC", arr([x[1] for x in rt], 8)))
        P.append(("RT_FLOW", arr([x[2] for x in rt], noc.FLOW_W)))
        P.append(("RT_OUT", arr([x[3] for x in rt], totOut)))
        P.append(("PRIO", arr(prio, 8)))
        self.params = P


HEADER_FILE = None


def emit(name, p, header):
    noc = NoC(p)
    for r in noc.routers.values():
        if r.user.payloadBits != noc.routers[r.nodeId].user.payloadBits:
            raise NotImplementedError
    for c in noc.channels:
        if c.srcId not in noc.routers or c.destId not in noc.routers:
            raise NotImplementedError("channel to an ungenerated router")
        if p.routerParams(c.srcId).payloadBits != p.routerParams(c.destId).payloadBits:
            raise NotImplementedError("ChannelWidthWidget")
    for g in noc.ingresses:
        if g.payloadBits != p.routerParams(g.destId).payloadBits:
            raise NotImplementedError("IngressWidthWidget")
    for e in noc.egresses:
        if e.payloadBits != p.routerParams(e.srcId).payloadBits:
            raise NotImplementedError("EgressWidthWidget")

    gens = {n: RouterGen(noc, r) for n, r in noc.routers.items()}
    FW = noc.FLOW_W
    VB = noc.virtualChannelBits
    L = []
    w = L.append
    w(header)
    w("module %s (" % name)
    w("    i_clk: input clock,")
    w("    i_rst: input reset,")
    for i, g in enumerate(noc.ingresses):
        pw = g.payloadBits
        w("    io_ingress_%d_flit_ready: output logic," % i)
        w("    io_ingress_%d_flit_valid: input logic," % i)
        w("    io_ingress_%d_flit_bits_head: input logic," % i)
        w("    io_ingress_%d_flit_bits_tail: input logic," % i)
        w("    io_ingress_%d_flit_bits_payload: input logic<%d>," % (i, pw))
        w("    io_ingress_%d_flit_bits_egress_id: input logic<%d>," % (i, noc.egressIdBits))
    for e, eg in enumerate(noc.egresses):
        pw = eg.payloadBits
        w("    io_egress_%d_flit_ready: input logic," % e)
        w("    io_egress_%d_flit_valid: output logic," % e)
        w("    io_egress_%d_flit_bits_head: output logic," % e)
        w("    io_egress_%d_flit_bits_tail: output logic," % e)
        w("    io_egress_%d_flit_bits_payload: output logic<%d>," % (e, pw))
        w("    io_egress_%d_flit_bits_ingress_id: output logic<%d>," % (e, noc.ingressIdBits))
    if p.hasCtrl:
        for n in range(noc.nNodes):
            w("    io_router_ctrl_%d_enable: input logic," % n)
            w("    io_router_ctrl_%d_write: input logic," % n)
            w("    io_router_ctrl_%d_addr: input logic<8>," % n)
            w("    io_router_ctrl_%d_wdata: input logic<32>," % n)
            w("    io_router_ctrl_%d_rdata: output logic<32>," % n)
    w(") {")

    def z(x):
        return max(1, x)

    for n, r in noc.routers.items():
        g = gens[n]
        pw = r.user.payloadBits
        ipl = z(sum(c.srcSpeedup for c in r.inParams))
        opl = z(sum(c.srcSpeedup for c in r.outParams))
        icv = z(sum(c.nVC for c in r.inParams))
        ocv = z(sum(c.nVC for c in r.outParams))
        ni = z(len(r.ingressParams))
        ne = z(len(r.egressParams))
        for d, cnt in (("in", ipl), ("out", opl)):
            w("    var r%d_%s_flit_valid: logic [%d];" % (n, d, cnt))
            w("    var r%d_%s_flit_head: logic [%d];" % (n, d, cnt))
            w("    var r%d_%s_flit_tail: logic [%d];" % (n, d, cnt))
            w("    var r%d_%s_flit_payload: logic<%d> [%d];" % (n, d, pw, cnt))
            w("    var r%d_%s_flit_flow: logic<%d> [%d];" % (n, d, FW, cnt))
            w("    var r%d_%s_flit_vc: logic<%d> [%d];" % (n, d, VB, cnt))
        w("    var r%d_in_credit_return: logic<%d>;" % (n, icv))
        w("    var r%d_in_vc_free: logic<%d>;" % (n, icv))
        w("    var r%d_out_credit_return: logic<%d>;" % (n, ocv))
        w("    var r%d_out_vc_free: logic<%d>;" % (n, ocv))
        w("    var r%d_ingress_ready: logic [%d];" % (n, ni))
        w("    var r%d_ingress_valid: logic [%d];" % (n, ni))
        w("    var r%d_ingress_head: logic [%d];" % (n, ni))
        w("    var r%d_ingress_tail: logic [%d];" % (n, ni))
        w("    var r%d_ingress_payload: logic<%d> [%d];" % (n, pw, ni))
        w("    var r%d_ingress_egress_id: logic<%d> [%d];" % (n, noc.egressIdBits, ni))
        w("    var r%d_egress_ready: logic [%d];" % (n, ne))
        w("    var r%d_egress_valid: logic [%d];" % (n, ne))
        w("    var r%d_egress_head: logic [%d];" % (n, ne))
        w("    var r%d_egress_tail: logic [%d];" % (n, ne))
        w("    var r%d_egress_payload: logic<%d> [%d];" % (n, pw, ne))
        w("    var r%d_egress_ingress_id: logic<%d> [%d];" % (n, noc.ingressIdBits, ne))
        w("    var r%d_ctrl_enable: logic;" % n)
        w("    var r%d_ctrl_write: logic;" % n)
        w("    var r%d_ctrl_addr: logic<8>;" % n)
        w("    var r%d_ctrl_wdata: logic<32>;" % n)
        w("    var r%d_ctrl_rdata: logic<32>;" % n)
        w("")
        w("    inst router_%d: Router #(" % n)
        for k, v in g.params:
            w("        %s: %s," % (k, v))
        w("    ) (")
        w("        i_clk,")
        w("        i_rst,")
        for port in ("in_flit_valid", "in_flit_head", "in_flit_tail", "in_flit_payload", "in_flit_flow",
                     "in_flit_vc", "in_credit_return", "in_vc_free", "out_flit_valid", "out_flit_head",
                     "out_flit_tail", "out_flit_payload", "out_flit_flow", "out_flit_vc", "out_credit_return",
                     "out_vc_free", "ingress_ready", "ingress_valid", "ingress_head", "ingress_tail",
                     "ingress_payload", "ingress_egress_id", "egress_ready", "egress_valid", "egress_head",
                     "egress_tail", "egress_payload", "egress_ingress_id", "ctrl_enable", "ctrl_write",
                     "ctrl_addr", "ctrl_wdata", "ctrl_rdata"):
            w("        %s: r%d_%s," % (port, n, port))
        w("    );")
        w("")

    buf_srcs = {}
    for c in noc.channels:
        depth = c.user.channelBuffer
        if not depth:
            continue
        s, d = c.srcId, c.destId
        nm = "cb_%d_%d" % (s, d)
        pw = noc.routers[d].user.payloadBits
        ls = c.srcSpeedup
        for x in ("in", "out"):
            w("    var %s_%s_flit_valid: logic [%d];" % (nm, x, ls))
            w("    var %s_%s_flit_head: logic [%d];" % (nm, x, ls))
            w("    var %s_%s_flit_tail: logic [%d];" % (nm, x, ls))
            w("    var %s_%s_flit_payload: logic<%d> [%d];" % (nm, x, pw, ls))
            w("    var %s_%s_flit_flow: logic<%d> [%d];" % (nm, x, FW, ls))
            w("    var %s_%s_flit_vc: logic<%d> [%d];" % (nm, x, VB, ls))
            w("    var %s_%s_credit_return: logic<%d>;" % (nm, x, c.nVC))
            w("    var %s_%s_vc_free: logic<%d>;" % (nm, x, c.nVC))
        w("    inst %s: ChannelBuffer #(" % nm)
        w("        DEPTH: %d, NVC: %d, LANES: %d, TRAV: 1'b1, PAYLOAD_W: %d, FLOW_W: %d, VC_BITS: %d," %
          (depth, c.nVC, ls, pw, FW, VB))
        w("    ) (")
        w("        i_clk,")
        w("        i_rst,")
        for port in ("flit_valid", "flit_head", "flit_tail", "flit_payload", "flit_flow", "flit_vc"):
            w("        in_%s: %s_in_%s," % (port, nm, port))
        w("        in_credit_return: %s_in_credit_return," % nm)
        w("        in_vc_free: %s_in_vc_free," % nm)
        for port in ("flit_valid", "flit_head", "flit_tail", "flit_payload", "flit_flow", "flit_vc"):
            w("        out_%s: %s_out_%s," % (port, nm, port))
        w("        out_credit_return: %s_out_credit_return," % nm)
        w("        out_vc_free: %s_out_vc_free," % nm)
        w("    );")
        buf_srcs[(s, d)] = nm

    fields = ("valid", "head", "tail", "payload", "flow", "vc")
    for n, r in noc.routers.items():
        g = gens[n]
        w("    always_comb {")
        if not r.inParams:
            for f in fields:
                w("        r%d_in_flit_%s[0] = 0;" % (n, f))
        for idx, c in enumerate(r.inParams):
            s = c.srcId
            gs = gens[s]
            oidx = noc.routers[s].outParams.index(c)
            olo = gs.out_port_lane_off[oidx]
            ilo = g.in_port_lane_off[idx]
            nm = buf_srcs.get((s, n))
            for j in range(c.srcSpeedup):
                for f in fields:
                    src = ("%s_out_flit_%s[%d]" % (nm, f, j)) if nm else ("r%d_out_flit_%s[%d]" % (s, f, olo + j))
                    w("        r%d_in_flit_%s[%d] = %s;" % (n, f, ilo + j, src))
        if r.outParams:
            for sig in ("credit_return", "vc_free"):
                parts = []
                for oidx, c in enumerate(r.outParams):
                    d = c.destId
                    nm = buf_srcs.get((n, d))
                    if nm:
                        parts.append("%s_in_%s" % (nm, sig))
                    else:
                        gd = gens[d]
                        iidx = noc.routers[d].inParams.index(c)
                        lo = gd.in_ch_vc_off[iidx]
                        parts.append("r%d_in_%s[%d:%d]" % (d, sig, lo + c.nVC - 1, lo))
                w("        r%d_out_%s = {%s};" % (n, sig, ", ".join(reversed(parts))))
        else:
            w("        r%d_out_credit_return = 0;" % n)
            w("        r%d_out_vc_free = 0;" % n)
        if not r.ingressParams:
            w("        r%d_ingress_valid[0] = 0;" % n)
            w("        r%d_ingress_head[0] = 0;" % n)
            w("        r%d_ingress_tail[0] = 0;" % n)
            w("        r%d_ingress_payload[0] = 0;" % n)
            w("        r%d_ingress_egress_id[0] = 0;" % n)
        for k, gi in enumerate(r.ingressParams):
            i = gi.ingressId
            w("        r%d_ingress_valid[%d] = io_ingress_%d_flit_valid;" % (n, k, i))
            w("        r%d_ingress_head[%d] = io_ingress_%d_flit_bits_head;" % (n, k, i))
            w("        r%d_ingress_tail[%d] = io_ingress_%d_flit_bits_tail;" % (n, k, i))
            w("        r%d_ingress_payload[%d] = io_ingress_%d_flit_bits_payload;" % (n, k, i))
            w("        r%d_ingress_egress_id[%d] = io_ingress_%d_flit_bits_egress_id;" % (n, k, i))
        if not r.egressParams:
            w("        r%d_egress_ready[0] = 0;" % n)
        for k, e in enumerate(r.egressParams):
            w("        r%d_egress_ready[%d] = io_egress_%d_flit_ready;" % (n, k, e.egressId))
        if p.hasCtrl:
            for sig in ("enable", "write", "addr", "wdata"):
                w("        r%d_ctrl_%s = io_router_ctrl_%d_%s;" % (n, sig, n, sig))
        else:
            for sig in ("enable", "write", "addr", "wdata"):
                w("        r%d_ctrl_%s = 0;" % (n, sig))
        w("    }")
        w("")

    for (s, d), nm in buf_srcs.items():
        c = [c for c in noc.channels if c.srcId == s and c.destId == d][0]
        gs, gd = gens[s], gens[d]
        olo = gs.out_port_lane_off[noc.routers[s].outParams.index(c)]
        lo = gd.in_ch_vc_off[noc.routers[d].inParams.index(c)]
        w("    always_comb {")
        for j in range(c.srcSpeedup):
            for f in fields:
                w("        %s_in_flit_%s[%d] = r%d_out_flit_%s[%d];" % (nm, f, j, s, f, olo + j))
        w("        %s_out_credit_return = r%d_in_credit_return[%d:%d];" % (nm, d, lo + c.nVC - 1, lo))
        w("        %s_out_vc_free = r%d_in_vc_free[%d:%d];" % (nm, d, lo + c.nVC - 1, lo))
        w("    }")
        w("")

    w("    always_comb {")
    for gi in noc.ingresses:
        r = noc.routers[gi.destId]
        k = r.ingressParams.index(gi)
        w("        io_ingress_%d_flit_ready = r%d_ingress_ready[%d];" % (gi.ingressId, gi.destId, k))
    for e in noc.egresses:
        r = noc.routers[e.srcId]
        k = r.egressParams.index(e)
        n = e.srcId
        w("        io_egress_%d_flit_valid = r%d_egress_valid[%d];" % (e.egressId, n, k))
        w("        io_egress_%d_flit_bits_head = r%d_egress_head[%d];" % (e.egressId, n, k))
        w("        io_egress_%d_flit_bits_tail = r%d_egress_tail[%d];" % (e.egressId, n, k))
        w("        io_egress_%d_flit_bits_payload = r%d_egress_payload[%d];" % (e.egressId, n, k))
        w("        io_egress_%d_flit_bits_ingress_id = r%d_egress_ingress_id[%d];" % (e.egressId, n, k))
    if p.hasCtrl:
        for n in range(noc.nNodes):
            if n in noc.routers:
                w("        io_router_ctrl_%d_rdata = r%d_ctrl_rdata;" % (n, n))
            else:
                w("        io_router_ctrl_%d_rdata = 0;" % n)
    w("    }")
    w("}")
    return "\n".join(L) + "\n", noc
