// 导入页：选择或拖入一个文件（或粘贴文字），读出文字放进新简历，再打开修改页核对。
(function () {
  "use strict";

  var data = JSON.parse(document.getElementById("import-data").textContent);
  var drop = document.getElementById("drop");
  var file = document.getElementById("file");
  var paste = document.getElementById("paste");
  var pasteGo = document.getElementById("paste-go");
  var errorBox = document.getElementById("imp-error");
  var busy = document.getElementById("imp-busy");
  var frame = document.getElementById("preview-frame");
  var box = document.getElementById("preview-box");
  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素
  var PAGE_HEIGHT = 1123;
  var TOO_BIG = "文件太大了（上限 " + Math.round(data.maxBytes / 1048576) + " MB），换一个小一点的文件，或者直接粘贴文字。";

  function fit() {
    var scale = box.clientWidth / PAGE_WIDTH;
    frame.style.transform = "scale(" + scale + ")";
    box.style.height = Math.ceil(PAGE_HEIGHT * scale) + "px";
  }
  window.addEventListener("resize", fit);
  fit();

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function setBusy(on) {
    busy.hidden = !on;
    drop.classList.toggle("busy", on);
    pasteGo.disabled = on;
    file.disabled = on;
  }

  function send(form) {
    errorBox.hidden = true;
    setBusy(true);
    fetch(data.uploadUrl, { method: "POST", body: form })
      .then(function (response) {
        return response.json().catch(function () {
          return { ok: false, error: response.status === 413 ? TOO_BIG : "导入失败，请再试一次。" };
        });
      })
      .then(function (result) {
        if (result.ok) {
          try {
            sessionStorage.setItem("step:" + data.cvId, "0"); // open the 导入结果 step first
          } catch (error) {
            // storage is only a convenience
          }
          window.location.href = result.next;
          return;
        }
        setBusy(false);
        showError(result.error || "导入失败，请再试一次。");
      })
      .catch(function () {
        setBusy(false);
        showError("连接失败，请再试一次。");
      });
  }

  function sendFile(picked) {
    if (!picked) {
      return;
    }
    if (picked.size > data.maxBytes) {
      showError(TOO_BIG);
      return;
    }
    var form = new FormData();
    form.append("file", picked);
    send(form);
  }

  file.addEventListener("change", function () {
    var picked = file.files[0];
    file.value = "";
    sendFile(picked);
  });

  ["dragenter", "dragover"].forEach(function (name) {
    drop.addEventListener(name, function (event) {
      event.preventDefault();
      drop.classList.add("over");
    });
  });
  ["dragleave", "drop"].forEach(function (name) {
    drop.addEventListener(name, function (event) {
      event.preventDefault();
      drop.classList.remove("over");
    });
  });
  drop.addEventListener("drop", function (event) {
    var files = event.dataTransfer && event.dataTransfer.files;
    if (files && files[0]) {
      sendFile(files[0]);
    }
  });
  // a file dropped next to the box must not open in the browser instead
  ["dragover", "drop"].forEach(function (name) {
    window.addEventListener(name, function (event) {
      event.preventDefault();
    });
  });

  pasteGo.addEventListener("click", function () {
    if (!paste.value.trim()) {
      showError("先粘贴一些文字，或者选择一个文件。");
      return;
    }
    var form = new FormData();
    form.append("text", paste.value);
    send(form);
  });
})();
