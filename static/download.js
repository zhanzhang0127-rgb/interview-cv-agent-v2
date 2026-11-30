// 下载页：左边是要下载的那一页简历（和 PDF 用同一个页面）；右边下载 PDF、Word，或者直接打印。
(function () {
  "use strict";

  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素
  var PAGE_HEIGHT = 1123; // A4 高 297mm
  var data = JSON.parse(document.getElementById("download-data").textContent);
  var frame = document.getElementById("dl-frame");
  var paper = document.getElementById("dl-paper");
  var message = document.getElementById("dl-msg");
  var pagesCheck = document.getElementById("check-pages");

  function sheetOf() {
    var page = frame.contentDocument;
    return page && page.querySelector(".sheet");
  }

  // How many A4 pages the CV takes when printed: every page keeps the sheet's top and bottom padding.
  function pageCount(sheet) {
    var style = window.getComputedStyle(sheet);
    var top = parseFloat(style.paddingTop) || 0;
    var bottom = parseFloat(style.paddingBottom) || 0;
    if (sheet.scrollHeight <= PAGE_HEIGHT + 1) {
      return { pages: 1, top: top, room: PAGE_HEIGHT - top - bottom };
    }
    var room = PAGE_HEIGHT - top - bottom;
    return { pages: Math.ceil((sheet.scrollHeight - top - bottom) / room), top: top, room: room };
  }

  function showPages(count, scale) {
    paper.querySelectorAll(".page-cut").forEach(function (cut) {
      cut.remove();
    });
    for (var page = 1; page < count.pages; page += 1) {
      var cut = document.createElement("div");
      cut.className = "page-cut";
      cut.style.top = Math.round((count.top + page * count.room) * scale) + "px";
      var label = document.createElement("span");
      label.textContent = "第 " + (page + 1) + " 页";
      cut.appendChild(label);
      paper.appendChild(cut);
    }
    pagesCheck.className = count.pages > 1 ? "warn" : "ok";
    pagesCheck.innerHTML = "";
    var name = document.createElement("span");
    name.className = "dl-label";
    name.textContent = "页数";
    pagesCheck.appendChild(name);
    var value = document.createElement("b");
    value.textContent = count.pages > 1 ? "超出一页（约 " + count.pages + " 页）" : "一页 A4";
    pagesCheck.appendChild(value);
    if (count.pages > 1) {
      var link = document.createElement("a");
      link.href = data.editUrl;
      link.textContent = "返回修改";
      pagesCheck.appendChild(link);
    }
  }

  function fit() {
    var sheet = sheetOf();
    if (!sheet) {
      return;
    }
    var scale = paper.clientWidth / PAGE_WIDTH;
    var height = Math.max(sheet.scrollHeight, PAGE_HEIGHT);
    frame.style.height = height + "px";
    frame.style.transform = "scale(" + scale + ")";
    paper.style.height = Math.ceil(height * scale) + "px";
    showPages(pageCount(sheet), scale);
  }

  frame.addEventListener("load", function () {
    fit();
    var images = frame.contentDocument.querySelectorAll("img");
    images.forEach(function (image) {
      if (!image.complete) {
        image.addEventListener("load", fit);
      }
    });
  });
  window.addEventListener("resize", fit);
  fit();

  // ------------------------------------------------------------------ downloads

  function say(text, kind) {
    message.textContent = text;
    message.className = "dl-msg" + (kind ? " " + kind : "");
  }

  function failure(response) {
    return response.json().then(function (body) {
      throw new Error(body.error || "下载失败，请再试一次。");
    }, function () {
      throw new Error("下载失败，请再试一次。");
    });
  }

  function download(button) {
    if (button.classList.contains("busy")) {
      return;
    }
    button.classList.add("busy");
    button.setAttribute("aria-busy", "true");
    say("正在生成…");
    fetch(button.getAttribute("data-url"))
      .then(function (response) {
        var type = response.headers.get("Content-Type") || "";
        if (!response.ok || type.indexOf("application/json") === 0) {
          return failure(response);
        }
        return response.blob();
      })
      .then(function (blob) {
        var link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = button.getAttribute("data-name");
        document.body.appendChild(link);
        link.click();
        setTimeout(function () {
          URL.revokeObjectURL(link.href);
          link.remove();
        }, 2000);
        say("已下载：" + button.getAttribute("data-name"), "ok");
      })
      .catch(function (error) {
        say(error.message || "下载失败，请再试一次。", "error");
      })
      .then(function () {
        button.classList.remove("busy");
        button.removeAttribute("aria-busy");
      });
  }

  document.querySelectorAll(".dl-format").forEach(function (button) {
    button.addEventListener("click", function () {
      download(button);
    });
  });

  // 打印: the browser's own print dialog for the CV alone (it can also save as PDF).
  document.getElementById("print-btn").addEventListener("click", function () {
    if (!sheetOf()) {
      return;
    }
    frame.contentWindow.focus();
    frame.contentWindow.print();
  });
})();
