// Diagnostic: trace the client's int32 varint reads (reader 0x12dc5f0) with values + buffer id.
(function () {
  const LOG = 'K:/TFD-Project-Handoff-20261121-round10/diag-ints.log';
  let fh = null;
  let first = true;
  function log(s) {
    try {
      if (!fh) fh = new File(LOG, first ? 'w' : 'a');
      fh.write(s + '\n');
      fh.flush();
      first = false;
    } catch (e) {}
  }
  try {
    const mod = Process.getModuleByName('M1-Win64-Shipping.exe');
    const target = mod.base.add(0x12dc5f0);
    let n = 0;
    let pend = null;
    Interceptor.attach(target, {
      onEnter(args) {
        try {
          if (n > 8000) { pend = null; return; }
          const self = args[0];
          const pos = parseInt(self.add(0x20).readU64().toString(), 10) || 0;
          let data = 0;
          try { data = self.add(0x18).readPointer().toString(); } catch (e) {}
          pend = { s: self, p0: pos, out: args[1], d: data };
        } catch (e) { pend = null; }
      },
      onLeave(ret) {
        if (!pend) return;
        try {
          const p1 = parseInt(pend.s.add(0x20).readU64().toString(), 10) || 0;
          let val = null;
          try { val = pend.out.readS32(); } catch (e) {}
          n++;
          log(JSON.stringify({ ev: 'i', d: pend.d, p0: pend.p0, p1: p1, v: val }));
        } catch (e) {}
        pend = null;
      },
    });
    log(JSON.stringify({ ev: 'ready', target: target.toString() }));
  } catch (e) {
    log(JSON.stringify({ ev: 'install_failed', msg: String(e) }));
  }
})();
