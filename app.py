"""简历助手新版（V2）。

现在做到 V2-02：选模板。先选用途（求职或求学），再看这个用途的 10 套模板，
每套都用同一个虚构学生的内容显示；点开可以看整页 A4 预览。
运行：python app.py，然后打开 http://127.0.0.1:5056
"""

import os
from urllib.parse import urlencode

from flask import Flask, abort, redirect, render_template, request, url_for

from resume import catalog, schools

ASSET_VERSION = "v2-02"


def create_app():
    app = Flask(__name__)

    def state_query(state, **changes):
        """The address query for this gallery state, with some values changed."""
        merged = dict(state, **changes)
        return "?" + urlencode({
            "purpose": merged["purpose"],
            "school": merged["school"],
            "lang": merged["lang"],
            "photo": "1" if merged["photo"] else "0",
        })

    app.jinja_env.globals.update(state_query=state_query, asset_version=ASSET_VERSION)

    @app.get("/")
    def home():
        return redirect(url_for("gallery"))

    @app.get("/templates")
    def gallery():
        state = catalog.read_state(request.args)
        return render_template(
            "gallery.html",
            state=state,
            templates=catalog.for_purpose(state["purpose"]),
            purposes=catalog.PURPOSES,
            counts={key: len(catalog.for_purpose(key)) for key in catalog.PURPOSES},
            schools=schools.SCHOOLS,
        )

    @app.get("/preview/<template_id>")
    def preview(template_id):
        template = catalog.get(template_id)
        if template is None:
            abort(404)
        state = catalog.read_state(request.args, purpose=template["purpose"])
        return render_template(
            "cv/page.html",
            thumb=request.args.get("thumb") == "1",
            back_url=url_for("gallery") + state_query(state),
            **catalog.page_context(template, state),
        )

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5056")), debug=False)
