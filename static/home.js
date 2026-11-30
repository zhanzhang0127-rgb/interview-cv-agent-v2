// 首页：右边几张简历是真实的模板页，按纸张的宽度缩小显示。
(function () {
  var PAGE_WIDTH = 794; // A4 宽 210mm，在 96 dpi 下约 794 像素

  function fit() {
    document.querySelectorAll(".paper").forEach(function (paper) {
      var frame = paper.querySelector("iframe");
      if (frame) {
        frame.style.transform = "scale(" + paper.clientWidth / PAGE_WIDTH + ")";
      }
    });
  }

  window.addEventListener("resize", fit);
  fit();
})();
