"""简历助手新版（V2）。

首页有三个开始方式；现在能用的是「现在直接创建」：
1. 选模板：先选用途（求职或求学），再看这个用途的 10 套模板，点开看整页预览，点「用这套模板」；
2. 填写：左边一步一步填，右边实时显示选好的模板；写好的经历可以让 AI 润色；
3. 下载：下载 PDF 或 Word，或者直接打印。
运行：python app.py，然后打开 http://127.0.0.1:5056
"""

import io
import os
from urllib.parse import urlencode

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, url_for

from resume import ai, catalog, export, fields, optimize, review, schools, store, word

ASSET_VERSION = "v2-10"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# Three real templates on the home page (the made-up student; the same pages the gallery shows).
SHOWCASE = (
    ("j01", "purpose=job&photo=1"),
    ("s04", "purpose=study&school=xjtlu&lang=zh&photo=1"),
    ("s05", "purpose=study&school=liverpool&lang=en&photo=0"),
)


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

    def state_query(state, **changes):
        """The address query for this gallery state, with some values changed."""
        merged = dict(state, **changes)
        query = {
            "purpose": merged["purpose"],
            "school": merged["school"],
            "lang": merged["lang"],
            "photo": "1" if merged["photo"] else "0",
        }
        if merged.get("cv"):
            query["cv"] = merged["cv"]
        return "?" + urlencode(query)

    app.jinja_env.globals.update(state_query=state_query, asset_version=ASSET_VERSION)

    def load_or_404(cv_id):
        doc = store.load_cv(cv_id)
        if doc is None:
            abort(404)
        return doc

    def cv_state(doc):
        return {"purpose": doc["purpose"], "lang": doc["lang"], "school": doc["school"] or schools.DEFAULT_SCHOOL,
                "photo": doc["photo"], "cv": doc["id"]}

    def photo_url(doc):
        path = store.photo_file(doc["id"])
        if not path:
            return ""
        return url_for("cv_photo", cv_id=doc["id"], v=int(path.stat().st_mtime))

    def sheet_context(doc):
        template = catalog.get(doc["template"]) or catalog.TEMPLATES[0]
        return catalog.page_context(template, cv_state(doc), cv=fields.to_view(doc), photo_url=photo_url(doc))

    def export_context(doc):
        """The CV as it is downloaded: the photo frame only when a photo was uploaded."""
        template = catalog.get(doc["template"]) or catalog.TEMPLATES[0]
        state = cv_state(doc)
        photo_path = store.photo_file(doc["id"])
        state["photo"] = bool(doc["photo"] and photo_path)
        ctx = catalog.page_context(template, state, cv=fields.to_view(doc),
                                   photo_url=photo_url(doc) if state["photo"] else "")
        return ctx, (photo_path if state["photo"] else None)

    def print_page(doc):
        """The CV alone, ready to print: styles, logos and photo are inside the page."""
        ctx, photo_path = export_context(doc)
        title = export.file_title(ctx["cv"], ctx["lang"])
        html = render_template("cv/print.html", css=export.css_text(), file_title=title, **ctx)
        return export.inline_images(html, photo_path), title

    def read_choice(form):
        """Template, school, language and photo posted from the preview page."""
        template = catalog.get(form.get("template", ""))
        if template is None:
            abort(400)
        return template, schools.get(form.get("school", "")).get("id"), \
            ("en" if form.get("lang") == "en" else "zh"), form.get("photo", "1") != "0"

    # ------------------------------------------------------------------ home and templates

    @app.get("/")
    def home():
        return render_template("home.html", entries=[
            {"id": "create", "title": "现在直接创建", "desc": "选模板，边填边看", "ready": True,
             "href": url_for("gallery")},
            {"id": "import", "title": "我已经有简历", "desc": "导入简历，逐条改好", "ready": False, "href": ""},
            {"id": "chat", "title": "我还没有简历", "desc": "一问一答，想起做过的事", "ready": False, "href": ""},
        ], showcase=[url_for("preview", template_id=template_id) + "?thumb=1&" + query
                     for template_id, query in SHOWCASE])

    @app.get("/templates")
    def gallery():
        state = catalog.read_state(request.args)
        return render_template(
            "gallery.html",
            state=state,
            templates=catalog.for_purpose(state["purpose"]),
            purposes=catalog.PURPOSES,
            schools=schools.SCHOOLS,
            back_url=url_for("edit", cv_id=state["cv"]) if state["cv"] else url_for("home"),
        )

    @app.get("/preview/<template_id>")
    def preview(template_id):
        template = catalog.get(template_id)
        if template is None:
            abort(404)
        state = catalog.read_state(request.args, purpose=template["purpose"])
        use_url = url_for("change_template", cv_id=state["cv"]) if state["cv"] else url_for("create_cv")
        return render_template(
            "cv/page.html",
            thumb=request.args.get("thumb") == "1",
            back_url=url_for("gallery") + state_query(state),
            use_url=use_url,
            **catalog.page_context(template, state),
        )

    # ------------------------------------------------------------------ the student's CV

    @app.post("/cv")
    def create_cv():
        template, school, lang, photo = read_choice(request.form)
        doc = fields.new_cv(template, school, lang, photo)
        store.save_cv(doc)
        return redirect(url_for("edit", cv_id=doc["id"]))

    @app.post("/cv/<cv_id>/template")
    def change_template(cv_id):
        """Another template for the same CV; everything already written is kept."""
        doc = load_or_404(cv_id)
        template, school, lang, photo = read_choice(request.form)
        doc.update(template=template["id"], purpose=template["purpose"], photo=photo,
                   school=school if template["purpose"] == "study" else "",
                   lang=lang if template["purpose"] == "study" else "zh")
        fields.follow_school(doc)
        store.save_cv(doc)
        return redirect(url_for("edit", cv_id=cv_id))

    @app.get("/cv/<cv_id>")
    def edit(cv_id):
        doc = load_or_404(cv_id)
        template = catalog.get(doc["template"]) or catalog.TEMPLATES[0]
        state = cv_state(doc)
        return render_template(
            "editor.html",
            doc=doc,
            template=template,
            sections=fields.SECTIONS[doc["purpose"]],
            gallery_url=url_for("gallery") + state_query(state),
            download_url=url_for("download", cv_id=cv_id),
            optimize_url=url_for("optimize_page", cv_id=cv_id),
            has_photo=bool(store.photo_file(cv_id)),
            has_key=bool(store.api_key()) or os.environ.get("V2_FAKE_AI") == "1",
        )

    @app.get("/cv/<cv_id>/sheet")
    def sheet(cv_id):
        doc = load_or_404(cv_id)
        if request.args.get("v") == "before" and doc.get("before_optimize"):
            doc = dict(doc, sections=doc["before_optimize"])
        return render_template("cv/page.html", thumb=True, back_url="", use_url="", **sheet_context(doc))

    @app.post("/cv/<cv_id>/save")
    def save(cv_id):
        doc = load_or_404(cv_id)
        fields.apply_edits(doc, request.get_json(silent=True))
        store.save_cv(doc)
        return jsonify(ok=True, sheet=render_template("cv/sheet.html", **sheet_context(doc)))

    @app.post("/cv/<cv_id>/polish")
    def polish(cv_id):
        doc = load_or_404(cv_id)
        payload = request.get_json(silent=True) or {}
        section = fields.all_sections().get(payload.get("section"), {})
        try:
            lines = ai.polish(payload.get("text", ""), lang=doc["lang"], section=section.get("title", ""),
                              target=doc["basics"].get("intent", ""))
        except ai.PolishError as error:
            return jsonify(ok=False, error=str(error), needs_key=error.needs_key)
        return jsonify(ok=True, lines=lines)

    @app.post("/cv/<cv_id>/photo")
    def upload_photo(cv_id):
        doc = load_or_404(cv_id)
        upload = request.files.get("photo")
        if upload is None:
            return jsonify(ok=False, error="没有收到照片。")
        error = store.save_photo(cv_id, upload.read(), upload.mimetype)
        if error:
            return jsonify(ok=False, error=error)
        doc["photo"] = True
        store.save_cv(doc)
        return jsonify(ok=True, sheet=render_template("cv/sheet.html", **sheet_context(doc)))

    @app.post("/cv/<cv_id>/photo/delete")
    def delete_photo(cv_id):
        doc = load_or_404(cv_id)
        store.delete_photo(cv_id)
        return jsonify(ok=True, sheet=render_template("cv/sheet.html", **sheet_context(doc)))

    @app.get("/cv/<cv_id>/photo")
    def cv_photo(cv_id):
        path = store.photo_file(cv_id)
        if not path:
            abort(404)
        return send_file(path, max_age=0)

    # ------------------------------------------------------------------ step 3: optimise (study CVs)

    def track_of(doc, asked=None):
        track = asked if asked in review.TRACKS else doc.get("study_track")
        return track if track in review.TRACKS else "taught"

    @app.get("/cv/<cv_id>/optimize")
    def optimize_page(cv_id):
        doc = load_or_404(cv_id)
        track = track_of(doc)
        return render_template(
            "optimize.html",
            doc=doc,
            template=catalog.get(doc["template"]) or catalog.TEMPLATES[0],
            review=review.score(doc, track),
            items=review.items(doc) if doc["purpose"] == "study" else [],
            tracks=review.TRACKS,
            track=track,
            step_keys=["basics"] + [section["key"] for section in fields.SECTIONS[doc["purpose"]]],
            edit_url=url_for("edit", cv_id=cv_id),
            gallery_url=url_for("gallery") + state_query(cv_state(doc)),
            download_url=url_for("download", cv_id=cv_id),
            has_key=bool(store.api_key()) or os.environ.get("V2_FAKE_AI") == "1",
            has_before=bool(doc.get("before_optimize")),
        )

    @app.get("/cv/<cv_id>/review")
    def review_json(cv_id):
        doc = load_or_404(cv_id)
        return jsonify(ok=True, review=review.score(doc, track_of(doc, request.args.get("track"))),
                       items=review.items(doc))

    @app.post("/cv/<cv_id>/optimize/item")
    def optimize_item(cv_id):
        doc = load_or_404(cv_id)
        payload = request.get_json(silent=True) or {}
        section = payload.get("section")
        if section not in optimize.SECTION_NAMES:
            return jsonify(ok=False, error="这一栏暂时不能优化。")
        try:
            index = int(payload.get("index", -1))
            entry = doc["sections"].get(section, [])[index] if index >= 0 else None
        except (IndexError, TypeError, ValueError):
            entry = None
        if not isinstance(entry, dict):
            return jsonify(ok=False, error="找不到这段经历，请刷新页面再试。")
        try:
            result = optimize.optimise(entry, section, track_of(doc, payload.get("track")), doc["lang"],
                                       doc["basics"].get("intent", ""))
        except ai.PolishError as error:
            return jsonify(ok=False, error=str(error), needs_key=error.needs_key)
        return jsonify(ok=True, **result)

    # ------------------------------------------------------------------ step 4: download

    @app.get("/cv/<cv_id>/download")
    def download(cv_id):
        doc = load_or_404(cv_id)
        ctx, _photo = export_context(doc)
        return render_template(
            "download.html",
            doc=doc,
            template=ctx["t"],
            file_title=export.file_title(ctx["cv"], ctx["lang"]),
            edit_url=url_for("edit", cv_id=cv_id),
            optimize_url=url_for("optimize_page", cv_id=cv_id),
            gallery_url=url_for("gallery") + state_query(cv_state(doc)),
            print_url=url_for("print_view", cv_id=cv_id),
            pdf_url=url_for("export_pdf", cv_id=cv_id),
            docx_url=url_for("export_docx", cv_id=cv_id),
            photo_missing=bool(doc["photo"]) and not store.photo_file(cv_id),
        )

    @app.get("/cv/<cv_id>/print")
    def print_view(cv_id):
        html, _title = print_page(load_or_404(cv_id))
        return html

    @app.get("/cv/<cv_id>/export.pdf")
    def export_pdf(cv_id):
        html, title = print_page(load_or_404(cv_id))
        try:
            data = export.html_to_pdf(html)
        except export.ExportError as error:
            return jsonify(ok=False, error=str(error)), 503
        return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True,
                         download_name=title + ".pdf", max_age=0)

    @app.get("/cv/<cv_id>/export.docx")
    def export_docx(cv_id):
        ctx, photo_path = export_context(load_or_404(cv_id))
        data = word.build(ctx, photo_path)
        return send_file(io.BytesIO(data), mimetype=DOCX_TYPE, as_attachment=True,
                         download_name=export.file_title(ctx["cv"], ctx["lang"]) + ".docx", max_age=0)

    # ------------------------------------------------------------------ settings (the AI key)

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        back = request.values.get("back", "")
        back = back if back.startswith("/cv/") and store.valid_id(back[4:]) else url_for("home")
        message = ""
        if request.method == "POST":
            current = store.load_settings()
            if request.form.get("action") == "clear":
                current.pop("deepseek_api_key", None)
                message = "已清除。"
            else:
                key = request.form.get("key", "").strip()
                if key:
                    current["deepseek_api_key"] = key[:200]
                    message = "已保存。"
            store.save_settings(current)
        saved = store.load_settings().get("deepseek_api_key", "")
        return render_template("settings.html", back=back, message=message,
                               saved_tail=saved[-4:] if saved else "", from_env=bool(os.environ.get("DEEPSEEK_API_KEY")))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5056")), debug=False)
