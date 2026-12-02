// 对话创建：左边一问一答，右边实时预览。问什么、怎么理解回答都在服务器（resume/chat.py），这里只负责显示和发送。
(function () {
  var data = JSON.parse(document.getElementById("chat-data").textContent);
  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素
  var log = byId("chat-log");
  var form = byId("chat-form");
  var input = byId("chat-text");
  var sendButton = byId("chat-send");
  var photoInput = byId("chat-photo");
  var frame = byId("preview-frame");
  var previewBox = byId("preview-box");
  var blank = byId("preview-blank");
  var overlay = byId("tpl-overlay");
  var cvId = data.cv;
  var urls = data.urls || {};
  var state = data.state;
  var busy = false;
  var unsaved = 100; // ids for messages shown before the conversation is saved

  function byId(id) {
    return document.getElementById(id);
  }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  }

  // ------------------------------------------------------------------ messages

  function render(messages, replaceAll) {
    if (replaceAll) {
      log.innerHTML = "";
    }
    messages.forEach(put);
    refreshChips();
    scrollDown();
  }

  function put(message) {
    var node = build(message);
    var old = log.querySelector('[data-id="' + message.id + '"]');
    if (old) {
      old.replaceWith(node);
    } else {
      log.appendChild(node);
    }
  }

  function build(message) {
    var row = make("div", "msg " + (message.role === "me" ? "me" : "bot"));
    row.setAttribute("data-id", message.id);
    if (message.text) {
      row.appendChild(make("div", "bubble", message.text));
    }
    if (message.card) {
      row.appendChild(cardView(message));
    }
    if (message.templates && state) {
      row.appendChild(templatePicker(4));
    }
    if (message.links && cvId) {
      row.appendChild(linksView());
    }
    if (message.chips && message.chips.length) {
      var chips = make("div", "chips");
      message.chips.forEach(function (item) {
        var button = make("button", "chip", item.label);
        button.type = "button";
        button.addEventListener("click", function () {
          chooseChip(item, chips);
        });
        chips.appendChild(button);
      });
      row.appendChild(chips);
    }
    return row;
  }

  function refreshChips() {
    // only the last message's buttons can still be used
    var rows = log.querySelectorAll(".msg");
    var lastRow = rows[rows.length - 1];
    log.querySelectorAll(".chips").forEach(function (chips) {
      chips.classList.toggle("used", !lastRow || chips.parentNode !== lastRow);
    });
  }

  function scrollDown() {
    log.scrollTop = log.scrollHeight;
  }

  function cardView(message) {
    var card = message.card;
    var box = make("div", "cv-card state-" + card.state);
    var head = make("div", "cv-card-head");
    head.appendChild(make("span", "", card.section));
    if (card.how === "ai") {
      head.appendChild(make("span", "tag-ai", "AI 整理"));
    }
    box.appendChild(head);
    if (card.kind === "entry") {
      box.appendChild(make("h4", "", [card.title, card.role].filter(Boolean).join(" · ") || "（还没有名称）"));
      var meta = [card.date, card.place].filter(Boolean).join(" · ");
      if (meta) {
        box.appendChild(make("p", "meta", meta));
      }
      box.appendChild(list(card.lines, card.added));
    } else if (card.kind === "education") {
      box.appendChild(make("h4", "", card.school || "（学校）"));
      var detail = [[card.major, card.degree].filter(Boolean).join(" · "), card.date].filter(Boolean).join(" · ");
      box.appendChild(make("p", "meta", detail || "（专业、学位、时间）"));
    } else if (card.kind === "list") {
      box.appendChild(list(card.lines));
    } else if (card.kind === "pairs") {
      var table = make("dl", "pairs");
      (card.pairs || []).forEach(function (pair) {
        table.appendChild(make("dt", "", pair[0]));
        table.appendChild(make("dd", "", pair[1]));
      });
      box.appendChild(table);
    } else {
      box.appendChild(make("p", "text", card.text));
    }
    var foot = make("div", "cv-card-foot");
    if (card.state === "saved") {
      foot.appendChild(make("span", "ok", "已写进简历"));
      if (cvId) {
        var edit = make("button", "link-btn", "改这段");
        edit.type = "button";
        edit.addEventListener("click", function () {
          post({ action: "revise", value: String(message.id) }, "改这段");
        });
        foot.appendChild(edit);
      }
      box.appendChild(foot);
    } else if (card.state === "applied") {
      foot.appendChild(make("span", "ok", "已写进简历"));
      box.appendChild(foot);
    } else if (card.state === "dropped") {
      foot.appendChild(make("span", "", "没有写进简历"));
      box.appendChild(foot);
    } else if (card.state === "revising") {
      foot.appendChild(make("span", "", "正在修改"));
      box.appendChild(foot);
    } else if (card.state === "replaced") {
      foot.appendChild(make("span", "", "已修改"));
      box.appendChild(foot);
    }
    return box;
  }

  function list(lines, added) {
    var ul = make("ul");
    (lines || []).forEach(function (line, index) {
      var item = make("li", "", line);
      if (added && added.indexOf(index) >= 0) {
        item.appendChild(make("span", "tag-ai tag-added", "AI 补充"));
      }
      ul.appendChild(item);
    });
    return ul;
  }

  function linksView() {
    var row = make("div", "chat-links");
    [["下载 PDF", urls.pdf, false], ["下载 Word", urls.docx, false], ["打印", urls.print, true]].forEach(function (item) {
      var link = make("a", "btn small " + (item[0] === "下载 PDF" ? "primary" : "ghost"), item[0]);
      link.href = item[1];
      if (item[2]) {
        link.target = "_blank";
        link.rel = "noopener";
      }
      row.appendChild(link);
    });
    return row;
  }

  // ------------------------------------------------------------------ templates

  function thumbUrl(id) {
    var query = "?thumb=1&purpose=" + encodeURIComponent(state.purpose) + "&school=" + encodeURIComponent(state.school) +
      "&lang=" + encodeURIComponent(state.lang) + "&photo=" + (state.photo ? "1" : "0");
    return data.preview.replace("__ID__", encodeURIComponent(id)) + query;
  }

  function templatePicker(limit) {
    var grid = make("div", "tpl-pick");
    var shown = limit ? state.templates.slice(0, limit) : state.templates;
    if (limit && !shown.some(function (item) { return item.id === state.template; })) {
      var current = state.templates.filter(function (item) { return item.id === state.template; })[0];
      if (current) {
        shown = shown.slice(0, limit - 1).concat([current]);
      }
    }
    shown.forEach(function (item) {
      var card = make("button", "tpl-card" + (item.id === state.template ? " on" : ""));
      card.type = "button";
      card.setAttribute("data-template", item.id);
      var thumb = make("span", "thumb");
      var mini = make("iframe");
      mini.src = thumbUrl(item.id);
      mini.loading = "lazy";
      mini.tabIndex = -1;
      mini.setAttribute("aria-hidden", "true");
      mini.title = item.name;
      thumb.appendChild(mini);
      card.appendChild(thumb);
      card.appendChild(make("span", "tpl-name", item.name));
      card.addEventListener("click", function () {
        closeOverlay();
        if (state.step === "template") {
          post({ action: "template", value: item.id }, "用「" + item.name + "」"); // the answer to 选一个模板
        } else {
          switchTemplate(item.id);
        }
      });
      grid.appendChild(card);
    });
    if (limit && state.templates.length > limit) {
      var more = make("button", "tpl-more", "看全部 " + state.templates.length + " 套");
      more.type = "button";
      more.addEventListener("click", openOverlay);
      grid.appendChild(more);
    }
    requestAnimationFrame(fitThumbs);
    return grid;
  }

  function fitThumbs() {
    document.querySelectorAll(".tpl-card .thumb").forEach(function (box) {
      var mini = box.querySelector("iframe");
      if (mini && box.clientWidth) {
        mini.style.transform = "scale(" + box.clientWidth / PAGE_WIDTH + ")";
      }
    });
  }

  function openOverlay() {
    if (!state) {
      return;
    }
    var all = byId("tpl-all");
    all.innerHTML = "";
    all.appendChild(templatePicker(0));
    overlay.hidden = false;
    requestAnimationFrame(fitThumbs);
    byId("tpl-close").focus();
  }

  function closeOverlay() {
    overlay.hidden = true;
  }

  function markTemplate() {
    document.querySelectorAll(".tpl-card").forEach(function (card) {
      card.classList.toggle("on", card.getAttribute("data-template") === state.template);
    });
  }

  function switchTemplate(id) {
    // another template from an earlier message or from 换模板: only the preview changes; the conversation stays where it is
    if (busy || !cvId || id === state.template) {
      return;
    }
    setBusy(true);
    fetch(urls.reply, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "template", value: id })
    })
      .then(function (response) {
        return response.json();
      })
      .then(function (result) {
        if (!result.ok) {
          showError(result.error || "出了点问题，请再试一次。");
          return;
        }
        state = result.state || state;
        (result.messages || []).forEach(put);
        refreshChips();
        markTemplate();
        showPreview();
      })
      .catch(function () {
        showError("连接失败，请再试一次。");
      })
      .then(function () {
        setBusy(false);
      });
  }

  byId("change-tpl").addEventListener("click", openOverlay);
  byId("tpl-close").addEventListener("click", closeOverlay);
  overlay.addEventListener("click", function (event) {
    if (event.target === overlay) {
      closeOverlay();
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !overlay.hidden) {
      closeOverlay();
    }
  });

  // ------------------------------------------------------------------ sending

  function chooseChip(item, chips) {
    if (busy || chips.classList.contains("used")) {
      return;
    }
    if (item.value === "upload") {
      photoInput.click();
      return;
    }
    post({ action: "chip", value: item.value, label: item.label }, item.label);
  }

  function showPending(text) {
    var row = make("div", "msg me pending");
    row.appendChild(make("div", "bubble", text));
    log.appendChild(row);
    var typing = make("div", "msg bot typing");
    typing.appendChild(make("div", "bubble", "正在整理"));
    log.appendChild(typing);
    scrollDown();
  }

  function clearPending() {
    log.querySelectorAll(".pending, .typing").forEach(function (node) {
      node.remove();
    });
  }

  function setBusy(on) {
    busy = on;
    sendButton.disabled = on;
    log.classList.toggle("busy", on);
  }

  function post(body, shown) {
    if (busy) {
      return;
    }
    setBusy(true);
    showPending(shown || body.text || "");
    fetch(cvId ? urls.reply : data.begin, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    })
      .then(function (response) {
        return response.json();
      })
      .then(function (result) {
        clearPending();
        if (!result.ok) {
          showError(result.error || "出了点问题，请再试一次。");
          return;
        }
        if (!cvId && result.cv) {
          cvId = result.cv;
          urls = result.urls;
          state = result.state;
          try {
            history.replaceState(null, "", urls.page);
          } catch (error) {
            // the address is only a convenience
          }
          render(result.messages, true);
        } else if (!cvId) {
          result.messages.forEach(function (message) {
            unsaved += 1;
            message.id = "u" + unsaved;
          });
          render(result.messages, false);
        } else {
          if (result.state) {
            state = result.state;
          }
          (result.changed || []).forEach(put);
          render(result.messages || [], false);
        }
        markTemplate();
        showPreview();
      })
      .catch(function () {
        clearPending();
        showError("连接失败，请再试一次。");
      })
      .then(function () {
        setBusy(false);
        input.focus();
      });
  }

  function showError(text) {
    var row = make("div", "msg bot error");
    row.appendChild(make("div", "bubble", text));
    log.appendChild(row);
    scrollDown();
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var text = input.value.trim();
    if (!text || busy) {
      return;
    }
    input.value = "";
    grow();
    post({ action: "text", text: text }, text);
  });

  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  function grow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
    input.style.overflowY = input.scrollHeight > 160 ? "auto" : "hidden";
  }
  input.addEventListener("input", grow);

  photoInput.addEventListener("change", function () {
    var picked = photoInput.files[0];
    photoInput.value = "";
    if (!picked || !cvId) {
      return;
    }
    var body = new FormData();
    body.append("photo", picked);
    setBusy(true);
    fetch(urls.photo, { method: "POST", body: body })
      .then(function (response) {
        return response.json().catch(function () {
          return { ok: false, error: response.status === 413 ? "照片太大了，换一张小一点的。" : "上传失败，请再试一次。" };
        });
      })
      .then(function (result) {
        setBusy(false);
        if (result.ok) {
          post({ action: "chip", value: "photo_done", label: "已上传照片" }, "已上传照片");
        } else {
          showError(result.error || "上传失败，请再试一次。");
        }
      })
      .catch(function () {
        setBusy(false);
        showError("上传失败，请再试一次。");
      });
  });

  // ------------------------------------------------------------------ preview

  function showPreview() {
    var actions = byId("preview-actions");
    if (!cvId || !state) {
      actions.hidden = true;
      return;
    }
    actions.hidden = false;
    byId("tpl-name").textContent = state.template_name;
    byId("dl-pdf").href = urls.pdf;
    byId("dl-docx").href = urls.docx;
    byId("dl-print").href = urls.print;
    blank.hidden = true;
    frame.hidden = false;
    frame.src = urls.sheet + "?t=" + Date.now();
  }

  function fitPreview() {
    var page = frame.contentDocument;
    var sheet = page && page.querySelector(".sheet");
    if (!sheet) {
      return;
    }
    var scale = previewBox.clientWidth / PAGE_WIDTH;
    var height = sheet.scrollHeight;
    frame.style.height = height + "px";
    frame.style.transform = "scale(" + scale + ")";
    previewBox.style.height = Math.ceil(height * scale) + "px";
  }

  frame.addEventListener("load", fitPreview);
  window.addEventListener("resize", function () {
    fitPreview();
    fitThumbs();
  });

  byId("preview-toggle").addEventListener("click", function () {
    var open = document.body.classList.toggle("show-preview");
    byId("preview-toggle").textContent = open ? "回到对话" : "预览";
    if (open) {
      requestAnimationFrame(fitPreview);
    }
  });

  render(data.messages || [], true);
  showPreview();
  input.focus();
})();
