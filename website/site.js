// Progressive enhancement only: without this file the waterline stands still
// halfway down the example page, and the commands are plain selectable text.
(function () {
  // ---- the waterline: drag the buoy, or focus it and use the arrow keys
  var stage = document.querySelector('.stage');
  var buoy = stage && stage.querySelector('.buoy');
  if (buoy) {
    var sheet = stage.querySelector('.sheet');
    var hint = stage.querySelector('.hint');
    var top = 46, level = parseFloat(getComputedStyle(stage).getPropertyValue('--lvl')) || 380;
    var floor = function () { return sheet.offsetHeight - 14; };
    var set = function (px) {
      level = Math.max(top, Math.min(floor(), px));
      stage.style.setProperty('--lvl', Math.round(level) + 'px');
      var shown = Math.round((level - top) / (floor() - top) * 100);
      buoy.setAttribute('aria-valuenow', shown);
      buoy.setAttribute('aria-valuetext', buoy.dataset.text.replace('%', shown + ' %'));
    };
    var touched = function () { stop = true; hint.classList.add('off'); };
    var stop = false;
    buoy.hidden = hint.hidden = false;
    set(level);

    buoy.addEventListener('pointerdown', function (e) {
      touched();
      buoy.setPointerCapture(e.pointerId);
      var from = e.clientY - level;
      var move = function (m) { set(m.clientY - from); };
      var end = function () {
        buoy.removeEventListener('pointermove', move);
        buoy.removeEventListener('pointerup', end);
        buoy.removeEventListener('pointercancel', end);
      };
      buoy.addEventListener('pointermove', move);
      buoy.addEventListener('pointerup', end);
      buoy.addEventListener('pointercancel', end);
    });
    buoy.addEventListener('keydown', function (e) {
      var to = { ArrowUp: level - 24, ArrowLeft: level - 24, ArrowDown: level + 24, ArrowRight: level + 24,
        PageUp: level - 120, PageDown: level + 120, Home: top, End: floor() }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      touched();
      set(to);
    });

    // Once, on arrival: the water rises from the bottom of the page to its
    // place, which shows what the buoy is for.
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches && scrollY < 100) {
      var rest = level, high = floor() - 20, begin;
      set(high);
      var rise = function (now) {
        if (stop) return;
        begin = begin || now;
        var t = Math.min(1, (now - begin) / 1800), ease = 1 - Math.pow(1 - t, 3);
        set(high + (rest - high) * ease);
        if (t < 1) requestAnimationFrame(rise);
      };
      requestAnimationFrame(rise);
    }
  }

  // ---- copy buttons, only where they can work
  if (!navigator.clipboard) return;
  document.querySelectorAll('.run').forEach(function (box) {
    var words = document.body.dataset;
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'copybtn';
    btn.textContent = words.copy;
    btn.setAttribute('aria-live', 'polite');
    var timer;
    btn.addEventListener('click', function () {
      navigator.clipboard.writeText(box.querySelector('code').textContent.trim()).then(function () {
        btn.textContent = words.copied;
        clearTimeout(timer);
        timer = setTimeout(function () { btn.textContent = words.copy; }, 2000);
      });
    });
    box.appendChild(btn);
  });
})();
