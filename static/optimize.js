// 优化页：左边是和样本对照的评分，下面逐段 AI 优化；右边实时预览。
// AI 的改写要点「采用」才写进简历；AI 补上的行带「AI 补充」标记，可以先删掉再采用。
(function () {
  "use strict";

  var data = JSON.parse(document.getElementById("optimize-data").textContent);
  var track = data.track;
  var frame = document.getElementById("preview-frame");
  var previewBox = document.getElementById("preview-box");
  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json();
    });
  }

  // ------------------------------------------------------------------ preview (as on the fill-in page)

  function fitPreview() {
    var page = frame.contentDocument;
    var sheet = page && page.querySelector(".sheet");
    if (!sheet) {
      return;
    }
    var scale = previewBox.clientWidth / PAGE_WIDTH;
    frame.style.height = sheet.scrollHeight + "px";
    frame.style.transform = "scale(" + scale + ")";
    previewBox.style.height = Math.ceil(sheet.scrollHeight * scale) + "px";
  }

  function showSheet(html) {
    var page = frame.contentDocument;
    var old = page && page.querySelector(".sheet");
    if (!old) {
      frame.contentWindow.location.reload();
      return;
    }
    old.outerHTML = html;
    fitPreview();
  }

  frame.addEventListener("load", fitPreview);
  window.addEventListener("resize", fitPreview);

  // 优化前 / 优化后: the CV as it was before the first accepted optimisation, and as it is now.
  var compare = document.getElementById("compare");
  var view = "after";

  function showView(next) {
    view = next;
    compare.querySelectorAll("button").forEach(function (button) {
      var on = button.getAttribute("data-view") === next;
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", on ? "true" : "false");
    });
    frame.src = data.sheetUrl + (next === "before" ? "?v=before" : "");
  }

  compare.querySelectorAll("button").forEach(function (button) {
    button.addEventListener("click", function () {
      var next = button.getAttribute("data-view");
      if (next !== view) {
        showView(next);
      }
    });
  });

  // ------------------------------------------------------------------ the score and the checks

  function renderReview(review) {
    if (!review) {
      return;
    }
    var ring = document.querySelector(".score-ring");
    ring.style.setProperty("--p", review.score);
    document.getElementById("score-num").textContent = review.score;
    document.getElementById("score-verdict").textContent = review.verdict;
    var box = document.getElementById("checks");
    var wasOpen = Boolean(box.querySelector("details[open]"));
    box.innerHTML = "";
    var todo = make("ul", "checks");
    var done = make("ul", "checks");
    var doneCount = 0;
    review.checks.forEach(function (check) {
      if (!check.applicable) {
        return;
      }
      var item = make("li", check.passed ? "ok" : "todo");
      item.appendChild(make("span", "check-mark", check.passed ? "✓" : "!"));
      var text = make("span", "check-text");
      text.appendChild(make("b", "", check.title));
      text.appendChild(make("small", "", check.evidence));
      item.appendChild(text);
      if (check.passed) {
        doneCount += 1;
        done.appendChild(item);
        return;
      }
      var fix = make("a", "check-fix", check.fix);
      fix.href = check.step === "optimize" ? "#ai-items" : data.editUrl;
      fix.setAttribute("data-step", check.step);
      item.appendChild(fix);
      todo.appendChild(item);
    });
    box.appendChild(todo);
    if (doneCount) {
      var details = make("details", "checks-done");
      details.open = wasOpen;
      details.appendChild(make("summary", "", "已做到 " + doneCount + " 项"));
      details.appendChild(done);
      box.appendChild(details);
    }
  }

  function refreshReview() {
    return fetch(data.reviewUrl + "?track=" + encodeURIComponent(track))
      .then(function (response) {
        return response.json();
      })
      .then(function (answer) {
        renderReview(answer.review);
      });
  }

  // A fix link opens the fill-in page at the right step.
  document.addEventListener("click", function (event) {
    var link = event.target.closest && event.target.closest(".check-fix");
    if (!link) {
      return;
    }
    var step = link.getAttribute("data-step");
    if (step === "optimize") {
      return;
    }
    var index = data.stepKeys.indexOf(step);
    try {
      if (index >= 0) {
        sessionStorage.setItem("step:" + data.cvId, String(index));
      }
    } catch (error) {
      // storage is only a convenience
    }
  });

  // ------------------------------------------------------------------ the kind of programme

  document.querySelectorAll(".opt-track button").forEach(function (button) {
    button.addEventListener("click", function () {
      track = button.getAttribute("data-track");
      document.querySelectorAll(".opt-track button").forEach(function (other) {
        var on = other === button;
        other.classList.toggle("on", on);
        other.setAttribute("aria-pressed", on ? "true" : "false");
      });
      postJson(data.saveUrl, { study_track: track }).then(refreshReview);
    });
  });

  // ------------------------------------------------------------------ AI 优化, one entry at a time

  function entryOf(card) {
    var list = data.sections[card.getAttribute("data-section")] || [];
    return list[Number(card.getAttribute("data-index"))];
  }

  function showError(out, answer) {
    out.hidden = false;
    out.className = "opt-out polish-out error";
    out.innerHTML = "";
    out.appendChild(make("span", "", answer.error || "连接失败，请再试一次。"));
    if (answer.needs_key) {
      var link = make("a", "", "去设置");
      link.href = data.settingsUrl;
      out.appendChild(link);
    }
  }

  function showSuggestion(card, answer) {
    var out = card.querySelector(".opt-out");
    out.hidden = false;
    out.className = "opt-out";
    out.innerHTML = "";
    var list = make("ul", "opt-new");
    answer.lines.forEach(function (line) {
      var item = make("li", line.added ? "added" : "");
      var text = make("span", "opt-text", line.text);
      text.contentEditable = "true"; // each suggested line can be changed before 采用
      text.spellcheck = false;
      text.title = "点击修改";
      text.addEventListener("keydown", function (event) {
        if (event.key === "Enter") {
          event.preventDefault(); // one line stays one line
        }
      });
      item.appendChild(text);
      if (line.added) {
        item.appendChild(make("span", "opt-added", "AI 补充"));
      }
      var remove = make("button", "opt-remove", "×");
      remove.type = "button";
      remove.title = "删掉这一条";
      remove.setAttribute("aria-label", "删掉这一条");
      remove.addEventListener("click", function () {
        item.remove();
      });
      item.appendChild(remove);
      list.appendChild(item);
    });
    out.appendChild(list);
    if (answer.why && answer.why.length) {
      out.appendChild(make("p", "opt-why", "改了什么：" + answer.why.join("；")));
    }
    if (answer.ask && answer.ask.length) {
      var ask = make("div", "opt-ask");
      ask.appendChild(make("b", "", "可以补充"));
      answer.ask.forEach(function (question) {
        ask.appendChild(make("span", "", question));
      });
      out.appendChild(ask);
    }
    var actions = make("div", "polish-actions");
    var accept = make("button", "btn primary small", "采用");
    accept.type = "button";
    accept.addEventListener("click", function () {
      var lines = Array.prototype.map.call(list.querySelectorAll(".opt-text"), function (node) {
        return node.textContent.replace(/\s+/g, " ").trim();
      }).filter(Boolean);
      apply(card, lines);
    });
    var reject = make("button", "btn ghost small", "不用");
    reject.type = "button";
    reject.addEventListener("click", function () {
      out.hidden = true;
    });
    actions.appendChild(accept);
    actions.appendChild(reject);
    out.appendChild(actions);
  }

  function optimise(card) {
    var button = card.querySelector(".opt-go");
    var out = card.querySelector(".opt-out");
    button.disabled = true;
    button.textContent = "优化中…";
    return postJson(data.itemUrl, {
      section: card.getAttribute("data-section"),
      index: Number(card.getAttribute("data-index")),
      track: track
    })
      .then(function (answer) {
        if (answer.ok) {
          showSuggestion(card, answer);
        } else {
          showError(out, answer);
        }
      })
      .catch(function () {
        showError(out, {});
      })
      .then(function () {
        button.disabled = false;
        button.textContent = "AI 优化";
      });
  }

  function apply(card, lines) {
    var section = card.getAttribute("data-section");
    var entry = entryOf(card);
    if (!entry || !lines.length) {
      return;
    }
    entry.text = lines.join("\n");
    var body = { sections: {}, keep_before: true };
    body.sections[section] = data.sections[section];
    postJson(data.saveUrl, body).then(function (result) {
      if (result.ok) {
        compare.hidden = false;
        if (view === "before") {
          showView("after");
        } else {
          showSheet(result.sheet);
        }
        var old = card.querySelector(".opt-lines");
        old.innerHTML = "";
        lines.forEach(function (line) {
          old.appendChild(make("li", "", line));
        });
        card.querySelector(".opt-out").hidden = true;
        card.classList.add("applied");
        refreshReview();
      }
    });
  }

  // 自己改: the entry's lines in a text box, one line per point; 保存 works like 采用.
  function editOwn(card) {
    var entry = entryOf(card);
    var list = card.querySelector(".opt-lines");
    var actions = card.querySelector(".opt-actions");
    var out = card.querySelector(".opt-out");
    if (!entry || card.querySelector(".opt-own")) {
      return;
    }
    var current = String(entry.text || "").split("\n").map(function (line) {
      return line.trim();
    }).filter(Boolean);
    var box = make("div", "opt-own");
    var area = make("textarea");
    area.value = current.join("\n");
    area.rows = Math.max(4, current.length + 1);
    area.setAttribute("aria-label", "每行一条");
    box.appendChild(area);
    var row = make("div", "polish-actions");
    var save = make("button", "btn primary small", "保存");
    save.type = "button";
    var cancel = make("button", "btn ghost small", "取消");
    cancel.type = "button";
    row.appendChild(save);
    row.appendChild(cancel);
    box.appendChild(row);

    function close() {
      box.remove();
      list.hidden = false;
      actions.hidden = false;
    }

    save.addEventListener("click", function () {
      var lines = area.value.split("\n").map(function (line) {
        return line.trim();
      }).filter(Boolean);
      if (!lines.length) {
        area.focus();
        return;
      }
      close();
      apply(card, lines);
    });
    cancel.addEventListener("click", close);
    list.hidden = true;
    actions.hidden = true;
    out.hidden = true;
    card.insertBefore(box, out);
    area.focus();
  }

  document.querySelectorAll(".opt-item").forEach(function (card) {
    card.querySelector(".opt-go").addEventListener("click", function () {
      optimise(card);
    });
    card.querySelector(".opt-edit").addEventListener("click", function () {
      editOwn(card);
    });
  });

  var all = document.getElementById("optimise-all");
  if (all) {
    all.addEventListener("click", function () {
      all.disabled = true;
      var cards = Array.prototype.slice.call(document.querySelectorAll(".opt-item"));
      cards.reduce(function (chain, card) {
        return chain.then(function () {
          return optimise(card);
        });
      }, Promise.resolve()).then(function () {
        all.disabled = false;
      });
    });
  }
})();
