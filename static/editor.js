// 填写页：左边一步一步填，右边实时显示选好的模板；改动自动保存；经历和自我评价可以让 AI 润色。
(function () {
  "use strict";

  var data = JSON.parse(document.getElementById("editor-data").textContent);
  var doc = data.doc;
  var study = doc.purpose === "study";
  var steps = [{ key: "basics", title: "基本信息", kind: "basics" }].concat(data.sections);
  if (data.importInfo) {
    steps.unshift({ key: "import", title: "导入结果", kind: "import" }); // what was read, and what still needs a place
  }
  var hasPhoto = data.hasPhoto;
  var current = 0;
  try {
    var remembered = Number(sessionStorage.getItem("step:" + doc.id));
    if (remembered > 0 && remembered < steps.length) {
      current = remembered;
    }
  } catch (error) {
    // private windows may refuse storage; start at the first step
  }

  var stepper = byId("stepper");
  var stepTitle = byId("step-title");
  var stepBody = byId("step-body");
  var prevButton = byId("prev-step");
  var nextButton = byId("next-step");
  var saveState = byId("save-state");
  var frame = byId("preview-frame");
  var previewBox = byId("preview-box");

  function byId(id) {
    return document.getElementById(id);
  }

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

  function button(className, text, onClick) {
    var node = make("button", className, text);
    node.type = "button";
    node.addEventListener("click", onClick);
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

  // ------------------------------------------------------------------ saving

  var timer = null;
  var saving = null; // the save in progress (a promise), or null
  var saveAgain = false;

  function payload() {
    return { basics: doc.basics, sections: doc.sections, photo: doc.photo };
  }

  function changed() {
    saveState.textContent = "未保存";
    clearTimeout(timer);
    timer = setTimeout(save, 600);
    renderStepper();
  }

  function save() {
    timer = null;
    if (saving) {
      saveAgain = true;
      return saving;
    }
    saveState.textContent = "保存中…";
    saving = postJson(data.saveUrl, payload())
      .then(function (result) {
        if (result.ok) {
          saveState.textContent = "已保存";
          showSheet(result.sheet);
        } else {
          saveState.textContent = "没有保存上";
        }
      })
      .catch(function () {
        saveState.textContent = "没有保存上，请检查网络";
      })
      .then(function () {
        saving = null;
        if (saveAgain) {
          saveAgain = false;
          return save();
        }
      });
    return saving;
  }

  // Save what is still waiting, then go on (used before leaving for the download step).
  function flush() {
    if (timer) {
      clearTimeout(timer);
      return save();
    }
    return saving || Promise.resolve();
  }

  // Save what is still waiting, then open another step (优化 or 下载).
  function leaveFor(url) {
    flush().then(function () {
      window.location.href = url;
    });
  }

  // Leaving the page (换模板, 返回) must not lose the last few keystrokes.
  window.addEventListener("pagehide", function () {
    if (timer && navigator.sendBeacon) {
      clearTimeout(timer);
      navigator.sendBeacon(data.saveUrl, new Blob([JSON.stringify(payload())], { type: "application/json" }));
    }
  });

  // ------------------------------------------------------------------ preview

  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素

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

  function showSheet(html) {
    var page = frame.contentDocument;
    var old = page && page.querySelector(".sheet");
    if (!old) {
      frame.contentWindow.location.reload();
      return;
    }
    old.outerHTML = html;
    page.querySelectorAll(".sheet img").forEach(function (image) {
      if (!image.complete) {
        image.addEventListener("load", fitPreview);
      }
    });
    fitPreview();
  }

  frame.addEventListener("load", fitPreview);
  window.addEventListener("resize", fitPreview);

  // ------------------------------------------------------------------ form pieces

  function field(label, value, placeholder, onInput, options) {
    options = options || {};
    var wrap = make("label", "field" + (options.wide ? " wide" : ""));
    if (label) {
      wrap.appendChild(make("span", "", label));
    }
    var box = make(options.multiline ? "textarea" : "input");
    if (options.multiline) {
      box.rows = options.rows || 5;
    } else {
      box.type = options.type || "text";
    }
    box.value = value || "";
    box.placeholder = placeholder || "";
    box.addEventListener("input", function () {
      onInput(box.value);
      changed();
    });
    wrap.appendChild(box);
    return { wrap: wrap, box: box };
  }

  function hasContent(entry) {
    return Object.keys(entry).some(function (key) {
      return String(entry[key] || "").trim() !== "";
    });
  }

  function emptyEntry(kind) {
    var keys = kind === "education"
      ? ["school", "major", "degree", "start", "end", "gpa", "courses"]
      : ["title", "role", "start", "end", "place", "text"];
    var entry = {};
    keys.forEach(function (key) {
      entry[key] = "";
    });
    return entry;
  }

  // AI 润色: a suggestion appears under the text; it replaces the text only after 采用.
  function polishBlock(section, getText, setText) {
    var wrap = make("div", "polish wide");
    var result = make("div", "polish-out");
    result.hidden = true;
    var trigger = button("btn ai small", "AI 润色", function () {
      trigger.disabled = true;
      trigger.textContent = "润色中…";
      result.hidden = true;
      result.innerHTML = "";
      postJson(data.polishUrl, { section: section.key, text: getText() })
        .then(function (answer) {
          result.hidden = false;
          if (answer.ok) {
            result.className = "polish-out";
            var list = make("ul");
            answer.lines.forEach(function (line) {
              list.appendChild(make("li", "", line));
            });
            result.appendChild(list);
            var actions = make("div", "polish-actions");
            actions.appendChild(button("btn primary small", "采用", function () {
              setText(answer.lines.join("\n"));
              result.hidden = true;
            }));
            actions.appendChild(button("btn ghost small", "不用", function () {
              result.hidden = true;
            }));
            result.appendChild(actions);
          } else {
            result.className = "polish-out error";
            result.appendChild(make("span", "", answer.error));
            if (answer.needs_key) {
              var link = make("a", "", "去设置");
              link.href = data.settingsUrl;
              result.appendChild(link);
            }
          }
        })
        .catch(function () {
          result.hidden = false;
          result.className = "polish-out error";
          result.textContent = "连接失败，请再试一次。";
        })
        .then(function () {
          trigger.disabled = false;
          trigger.textContent = "AI 润色";
        });
    });
    wrap.appendChild(trigger);
    wrap.appendChild(result);
    return wrap;
  }

  // ------------------------------------------------------------------ steps

  function renderBasics() {
    var basics = doc.basics;
    var grid = make("div", "field-grid");
    [
      ["name", "姓名", "例：陈思远"],
      ["intent", study ? "申请方向" : "求职意向", study ? "例：数据科学硕士" : "例：数据分析实习生"],
      ["phone", "电话", "例：138-0000-0000"],
      ["email", "邮箱", "例：name@example.com"],
      ["city", "城市", "例：苏州"]
    ].concat(study ? [] : [["gender", "性别", "可不填"], ["age", "年龄", "例：22"]]).forEach(function (item) {
      grid.appendChild(field(item[1], basics[item[0]], item[2], function (value) {
        basics[item[0]] = value;
      }, { type: item[0] === "email" ? "email" : "text" }).wrap);
    });
    stepBody.appendChild(grid);
    stepBody.appendChild(photoRow());
  }

  function photoRow() {
    var row = make("div", "photo-row");
    var thumb = make("div", "photo-thumb");
    if (hasPhoto) {
      var image = make("img");
      image.src = data.photoShowUrl + "?t=" + Date.now();
      image.alt = "照片";
      thumb.appendChild(image);
    } else {
      thumb.textContent = "照片";
    }
    row.appendChild(thumb);

    var actions = make("div", "photo-actions");
    var pick = make("label", "btn ghost small", hasPhoto ? "换一张" : "上传照片");
    var file = make("input");
    file.type = "file";
    file.accept = "image/jpeg,image/png,image/webp";
    file.hidden = true;
    file.addEventListener("change", function () {
      if (file.files[0]) {
        uploadPhoto(file.files[0]);
      }
    });
    pick.appendChild(file);
    actions.appendChild(pick);
    if (hasPhoto) {
      actions.appendChild(button("btn ghost small", "删除照片", deletePhoto));
    }
    var toggle = make("label", "check");
    var box = make("input");
    box.type = "checkbox";
    box.checked = Boolean(doc.photo);
    box.addEventListener("change", function () {
      doc.photo = box.checked;
      changed();
    });
    toggle.appendChild(box);
    toggle.appendChild(make("span", "", "简历上放照片"));
    actions.appendChild(toggle);
    var message = make("p", "field-error");
    message.id = "photo-error";
    actions.appendChild(message);
    row.appendChild(actions);
    return row;
  }

  // A WebP photo is turned into a JPEG before it is sent, so the Word download can show it too.
  function asJpeg(file) {
    if (file.type !== "image/webp" || !window.createImageBitmap) {
      return Promise.resolve(file);
    }
    return createImageBitmap(file).then(function (bitmap) {
      var scale = Math.min(1, 1200 / Math.max(bitmap.width, bitmap.height));
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      var context = canvas.getContext("2d");
      context.fillStyle = "#fff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          resolve(blob ? new File([blob], "photo.jpg", { type: "image/jpeg" }) : file);
        }, "image/jpeg", 0.92);
      });
    }).catch(function () {
      return file;
    });
  }

  function uploadPhoto(original) {
    asJpeg(original).then(sendPhoto);
  }

  function sendPhoto(file) {
    var form = new FormData();
    form.append("photo", file);
    fetch(data.photoUrl, { method: "POST", body: form })
      .then(function (response) {
        return response.json();
      })
      .then(function (result) {
        if (result.ok) {
          hasPhoto = true;
          doc.photo = true;
          showSheet(result.sheet);
          render();
        } else {
          byId("photo-error").textContent = result.error;
        }
      })
      .catch(function () {
        byId("photo-error").textContent = "上传失败，请再试一次。";
      });
  }

  function deletePhoto() {
    fetch(data.photoDeleteUrl, { method: "POST" })
      .then(function (response) {
        return response.json();
      })
      .then(function (result) {
        hasPhoto = false;
        showSheet(result.sheet);
        render();
      });
  }

  function renderList(section) {
    var list = doc.sections[section.key];
    if (!Array.isArray(list)) {
      list = doc.sections[section.key] = [];
    }
    if (!list.length) {
      list.push(emptyEntry(section.kind));
    }
    list.forEach(function (entry, index) {
      stepBody.appendChild(entryCard(section, entry, index, list));
    });
    stepBody.appendChild(button("btn ghost add", "+ 添加一段", function () {
      list.push(emptyEntry(section.kind));
      render();
      changed();
    }));
  }

  function entryCard(section, entry, index, list) {
    var card = make("div", "entry-card");
    var head = make("div", "entry-head");
    head.appendChild(make("strong", "", section.title + " " + (index + 1)));
    if (list.length > 1 || hasContent(entry)) {
      head.appendChild(button("link-btn", "删除", function () {
        list.splice(index, 1);
        render();
        changed();
      }));
    }
    card.appendChild(head);

    var grid = make("div", "field-grid");
    function add(key, label, placeholder, options) {
      var item = field(label, entry[key], placeholder, function (value) {
        entry[key] = value;
      }, options);
      grid.appendChild(item.wrap);
      return item;
    }
    if (section.kind === "education") {
      add("school", "学校", "例：西交利物浦大学");
      add("major", "专业", "例：信息管理与信息系统");
      add("degree", "学历", "例：本科");
      add("gpa", "GPA", "例：3.6/4.0");
      add("start", "开始时间", "例：2023.09");
      add("end", "结束时间", "例：2027.06");
      add("courses", "主修课程", "可选", { wide: true });
    } else {
      add("title", section.title_label, "");
      add("role", section.role_label, "");
      add("start", "开始时间", "例：2025.07");
      add("end", "结束时间", "例：2025.09 或 至今");
      add("place", "地点", "可选", { wide: true });
      var text = add("text", "内容", "每行一条：做了什么、怎么做的、结果怎样", { multiline: true, rows: 5, wide: true });
      grid.appendChild(polishBlock(section, function () {
        return entry.text;
      }, function (value) {
        entry.text = value;
        text.box.value = value;
        changed();
      }));
    }
    card.appendChild(grid);
    return card;
  }

  var HINTS = {
    awards: "每行一项，例：2024 年 校级学业优秀奖学金",
    publications: "每行一项，例：海报：《……》，校内科研展示会，2024 年 10 月",
    activities: "每行一项，例：学生会宣传部 干事（2023 – 2024）",
    skills: "每行一项，例：\n技能：Python、SQL、Excel\n语言：英语 CET-6",
    summary: "两三句话：你的特点，以及想做什么"
  };

  function renderTextual(section) {
    var item = field("", doc.sections[section.key], HINTS[section.key] || "每行一项", function (value) {
      doc.sections[section.key] = value;
    }, { multiline: true, rows: section.kind === "text" ? 5 : 7, wide: true });
    stepBody.appendChild(item.wrap);
    if (section.kind === "text") {
      stepBody.appendChild(polishBlock(section, function () {
        return doc.sections[section.key];
      }, function (value) {
        doc.sections[section.key] = value;
        item.box.value = value;
        changed();
      }));
    }
  }

  // ------------------------------------------------------------------ 导入结果 (CVs made by 导入简历)

  function countLabel(step) {
    if (step.kind === "basics") {
      var filled = ["name", "intent", "phone", "email", "city"].concat(study ? [] : ["gender", "age"]).filter(function (key) {
        return String(doc.basics[key] || "").trim() !== "";
      }).length;
      return filled ? "已填 " + filled + " 项" : "未识别";
    }
    var value = doc.sections[step.key];
    if (Array.isArray(value)) {
      var count = value.filter(hasContent).length;
      return count ? count + " 段" : "未识别";
    }
    var lines = String(value || "").split("\n").filter(function (line) {
      return line.trim() !== "";
    }).length;
    if (!lines) {
      return "未识别";
    }
    return step.kind === "text" ? "已填" : lines + " 项";
  }

  function renderImport() {
    var info = data.importInfo;
    var head = make("div", "imp-head");
    head.appendChild(make("span", "imp-file", info.file || "粘贴的文字"));
    var again = make("a", "", "重新导入");
    again.href = data.importUrl;
    head.appendChild(again);
    stepBody.appendChild(head);

    var list = make("ul", "imp-found");
    steps.forEach(function (step, index) {
      if (step.kind === "import") {
        return;
      }
      var label = countLabel(step);
      var item = make("li", label === "未识别" ? "empty" : "ok");
      var jump = button("imp-jump", "", function () {
        go(index);
      });
      jump.appendChild(make("span", "", step.title));
      jump.appendChild(make("small", "", label));
      item.appendChild(jump);
      list.appendChild(item);
    });
    stepBody.appendChild(list);

    var blocks = info.unassigned || [];
    if (blocks.length) {
      stepBody.appendChild(make("h3", "imp-sub", "未识别的内容（" + blocks.length + "）"));
      blocks.forEach(function (block, index) {
        var card = make("div", "imp-block");
        if (block.from) {
          card.appendChild(make("span", "imp-from", block.from));
        }
        card.appendChild(make("p", "imp-text", block.text));
        var row = make("div", "imp-place");
        var select = make("select");
        select.setAttribute("aria-label", "放到哪一栏");
        steps.forEach(function (step) {
          if (step.kind === "import" || step.kind === "basics") {
            return;
          }
          var option = make("option", "", step.title);
          option.value = step.key;
          option.selected = step.key === block.guess;
          select.appendChild(option);
        });
        row.appendChild(select);
        row.appendChild(button("btn primary small", "放入", function () {
          place(index, select.value, row);
        }));
        row.appendChild(button("btn ghost small", "忽略", function () {
          place(index, "", row);
        }));
        card.appendChild(row);
        stepBody.appendChild(card);
      });
    }

    if (info.text) {
      var source = make("details", "imp-source");
      source.appendChild(make("summary", "", "查看原文"));
      source.appendChild(make("pre", "", info.text));
      stepBody.appendChild(source);
    }
  }

  // Put one block into a section (or drop it); the server files it the same way the import did.
  function place(index, key, row) {
    row.querySelectorAll("button, select").forEach(function (control) {
      control.disabled = true;
    });
    flush()
      .then(function () {
        return postJson(data.placeUrl, { index: index, section: key });
      })
      .then(function (result) {
        if (!result.ok) {
          window.location.reload();
          return;
        }
        doc.sections = result.sections;
        data.importInfo.unassigned = result.unassigned;
        showSheet(result.sheet);
        render();
      })
      .catch(function () {
        window.location.reload();
      });
  }

  function stepFilled(step) {
    if (step.kind === "import") {
      return true;
    }
    if (step.kind === "basics") {
      return hasContent(doc.basics);
    }
    var value = doc.sections[step.key];
    if (Array.isArray(value)) {
      return value.some(hasContent);
    }
    return String(value || "").trim() !== "";
  }

  function renderStepper() {
    stepper.innerHTML = "";
    steps.forEach(function (step, index) {
      var item = button("step-item" + (index === current ? " on" : "") + (stepFilled(step) ? " filled" : ""), "", function () {
        go(index);
      });
      item.appendChild(make("b", "", String(index + 1)));
      item.appendChild(make("span", "", step.title));
      if (index === current) {
        item.setAttribute("aria-current", "step");
      }
      stepper.appendChild(item);
    });
  }

  function render() {
    var step = steps[current];
    stepTitle.textContent = step.title;
    stepBody.innerHTML = "";
    if (step.kind === "import") {
      renderImport();
    } else if (step.kind === "basics") {
      renderBasics();
    } else if (step.kind === "education" || step.kind === "entries") {
      renderList(step);
    } else {
      renderTextual(step);
    }
    prevButton.disabled = current === 0;
    var last = current === steps.length - 1;
    nextButton.textContent = last ? "下一步：优化" : "下一步：" + steps[current + 1].title;
    renderStepper();
    try {
      sessionStorage.setItem("step:" + doc.id, String(current));
    } catch (error) {
      // storage is only a convenience
    }
  }

  function go(index) {
    current = Math.max(0, Math.min(steps.length - 1, index));
    render();
    window.scrollTo(0, 0);
  }

  prevButton.addEventListener("click", function () {
    go(current - 1);
  });
  nextButton.addEventListener("click", function () {
    if (current === steps.length - 1) {
      leaveFor(data.optimizeUrl);
    } else {
      go(current + 1);
    }
  });
  [["go-optimize", data.optimizeUrl], ["go-download", data.downloadUrl]].forEach(function (pair) {
    byId(pair[0]).addEventListener("click", function (event) {
      event.preventDefault();
      leaveFor(pair[1]);
    });
  });

  render();
})();
