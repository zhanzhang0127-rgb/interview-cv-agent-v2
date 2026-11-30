// 模板列表页：缩略图按卡片宽度缩放；换学校时带着其他选择跳到新地址。
(function () {
  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素

  function fitThumbs() {
    document.querySelectorAll(".thumb").forEach(function (box) {
      var frame = box.querySelector("iframe");
      if (frame) {
        frame.style.transform = "scale(" + box.clientWidth / PAGE_WIDTH + ")";
      }
    });
  }

  window.addEventListener("resize", fitThumbs);
  fitThumbs();

  var select = document.getElementById("school-select");
  if (select) {
    select.addEventListener("change", function () {
      location.href = select.getAttribute("data-base").replace("__SCHOOL__", encodeURIComponent(select.value));
    });
  }
})();
