/* Shared by the HTTP browser and embedded in the two standalone readers. */
function makeLanguageControl(onChange) {
  const selector = document.getElementById('language');
  const key = 'apt-bench-ui-language';
  const requested = new URL(location.href).searchParams.get('lang');
  let saved;
  try { saved = localStorage.getItem(key); } catch {}
  const supported = value => value === 'zh' || value === 'en';
  let current = supported(requested) ? requested : supported(saved) ? saved : 'zh';

  function apply() {
    document.documentElement.lang = current === 'zh' ? 'zh-CN' : 'en';
    selector.value = current;
    try { localStorage.setItem(key, current); } catch {}
  }
  selector.onchange = () => {
    current = selector.value;
    const url = new URL(location.href);
    url.searchParams.set('lang', current);
    try { history.replaceState(null, '', url); } catch {}
    apply();
    onChange();
  };
  apply();
  return {
    get code() { return current; },
    text(zh, en) { return current === 'zh' ? zh : en; }
  };
}
