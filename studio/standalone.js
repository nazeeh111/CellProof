/* No imports from the regression document. It contributes inert JSON only. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  function save(filename, text, type = "application/json") {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const a = document.createElement("a");
    a.download = filename;
    a.href = url;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  async function run() {
    try {
      const s = $("ticket-data").textContent.trim();
      const raw = new TextDecoder("utf-8", { fatal: true }).decode(
        Uint8Array.from(atob(s), (c) => c.charCodeAt(0)),
      );
      const doc = await CellTrial.reproduce(JSON.parse(raw), async (x) => {
        $("testStart").textContent =
          "Checking the original failure · " + x.simulations + " simulations…";
        await CellReceipt.wait();
      });
      $("testStart").textContent = "Tracing the controller and checking the repair…";
      await CellReceipt.wait();
      const r = CellReceipt.review($("ticketResults"), doc, save, true);
      $("testStart").textContent = "Failure reproduced. The proposed edit is being tested below.";
      document.ondragover = (e) => e.preventDefault();
      document.ondrop = (e) => {
        e.preventDefault();
        const file = e.dataTransfer?.files[0];
        if (file) return r.check(file, file.name);
      };
      await r.ready;
      $("testStart").hidden = true;
    } catch (error) {
      $("ticketResults").hidden = true;
      $("testStart").textContent = "Regression could not be reproduced. " + error.message;
      $("testStart").className = "bad";
    }
  }
  run();
})();
