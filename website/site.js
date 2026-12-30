// Progressive enhancement only: without this file the waterline stands still
// halfway down the example page, and the commands are plain selectable text.
(function () {
  // ---- the waterline: it floats along while the page scrolls, and the buoy
  // can be dragged or moved with the arrow keys
  var stage = document.querySelector('.stage');
  var buoy = stage && stage.querySelector('.buoy');
  if (buoy) {
    var sheet = stage.querySelector('.sheet');
    var hint = stage.querySelector('.hint');
    var calm = matchMedia('(prefers-reduced-motion: reduce)');
    var top = 46;
    var rest = parseFloat(getComputedStyle(stage).getPropertyValue('--lvl')) || 372;
    var touched = false;
    var level = rest, goal = rest, pull = 6, last = 0;
    var floor = function () { return sheet.offsetHeight - 14; };
    var clamp = function (px) { return Math.max(top, Math.min(floor(), px)); };
    var stageTop = function () { return stage.getBoundingClientRect().top; };
    var set = function (px) {
      level = clamp(px);
      stage.style.setProperty('--lvl', level.toFixed(1) + 'px');
      hint.classList.toggle('off', touched || level > floor() - 110);
      var shown = Math.round((level - top) / (floor() - top) * 100);
      buoy.setAttribute('aria-valuenow', shown);
      buoy.setAttribute('aria-valuetext', buoy.dataset.text.replace('%', shown + ' %'));
    };
    // Towards the goal a little behind it, as something afloat would move.
    var float = function (now) {
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      set(level + (goal - level) * (1 - Math.exp(-pull * dt)));
      if (Math.abs(goal - level) > 0.4) requestAnimationFrame(float);
      else { set(goal); last = 0; }
    };
    var floatTo = function (px, strength) {
      goal = clamp(px);
      pull = strength;
      if (!last) { last = performance.now(); requestAnimationFrame(float); }
    };

    // The height on the screen where the water stays while the page moves:
    // where the buoy rests on arrival, or a bit below the middle where the
    // example page starts further down, as on a phone.
    var line = stageTop() + scrollY + rest;
    if (line > innerHeight * 0.75) line = innerHeight * 0.58;

    // By hand: the water follows at once, and stays at that height of the
    // screen from then on.
    var place = function (px) {
      touched = true;
      goal = clamp(px);
      set(goal);
      line = stageTop() + level;
    };
    buoy.hidden = hint.hidden = false;
    set(level);

    addEventListener('scroll', function () {
      if (calm.matches) return;
      var box = stage.getBoundingClientRect();
      if (box.bottom < -200 || box.top > innerHeight + 200) return;
      floatTo(line - box.top, 9);
    }, { passive: true });

    buoy.addEventListener('pointerdown', function (e) {
      buoy.setPointerCapture(e.pointerId);
      var from = e.clientY - level;
      var move = function (m) { place(m.clientY - from); };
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
      place(to);
    });

    // Once, on arrival: the water rises from the bottom of the page to its
    // place, which shows what the buoy is for.
    if (!calm.matches && scrollY < 100) {
      set(floor());
      floatTo(line - stageTop(), 2.2);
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
