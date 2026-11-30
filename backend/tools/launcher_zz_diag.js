// Diagnostic: ring-buffer the reader's call sequence; flush the tail when a big copy appears.
(function () {
  const LOG = 'K:/TFD-Project-Handoff-20261121-round10/diag-dump.log';
  let fh = null;
  let first = true;
  function log(obj) {
    try {
      if (!fh) fh = new File(LOG, first ? 'w' : 'a');
      fh.write(JSON.stringify(obj) + '\n');
      fh.flush();
      first = false;
    } catch (e) {}
  }
  const ring = [];
  const RING = 300;
  let dumps = 0;
  try {
    const mod = Process.getModuleByName('M1-Win64-Shipping.exe');
    let rva = 0x3451100;
    try {
      if (typeof LAUNCH !== 'undefined' && LAUNCH && LAUNCH.diag_target) {
        rva = parseInt(String(LAUNCH.diag_target), 16);
      }
    } catch (e) {}
    const target = mod.base.add(rva);
    let total = 0;
    Interceptor.attach(target, {
      onEnter(args) {
        try {
          const self = args[0];
          const data = self.add(0x18).readPointer();
          const num = parseInt(self.add(0x20).readU64().toString(), 10) || 0;
          const cnt = parseInt(args[2].toString(), 16) || 0;
          total++;
          ring.push({ s: self.toString(), d: data.toString(), pos: num, size: cnt });
          if (ring.length > RING) ring.shift();
          if (cnt >= 2048 && dumps < 4) {
            dumps++;
            log({ ev: 'dump', total, big: cnt, buf: data.toString(), pos: num });
            for (let i = 0; i < ring.length; i++) log(ring[i]);
            ring.length = 0;
          }
        } catch (e) {}
      },
    });
    log({ ev: 'ready', target: target.toString() });
  } catch (e) {
    log({ ev: 'install_failed', msg: String(e) });
  }
})();
