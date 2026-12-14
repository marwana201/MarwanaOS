(function () {
  var params = new URLSearchParams(window.location.search);
  var qLang = (params.get('lang') || '').toLowerCase();
  var stored = '';
  try { stored = (localStorage.getItem('marwana_lang') || '').toLowerCase(); } catch (e) {}
  var nav = (navigator.language || 'nl').toLowerCase().slice(0, 2);
  var lang = (qLang === 'nl' || qLang === 'en') ? qLang
           : (stored === 'nl' || stored === 'en') ? stored
           : (nav === 'nl' ? 'nl' : 'en');

  document.documentElement.lang = lang;

  var DICT = {
    nl: {
      'invite.title': 'MarwanaOS Uitnodiging',
      'invite.loading': 'Uitnodiging laden…',
      'invite.create_sub': 'Maak je MarwanaOS-account aan om deze uitnodiging te accepteren.',
      'invite.email': 'E-mailadres',
      'invite.username': 'Gebruikersnaam',
      'invite.display_name': 'Weergavenaam',
      'invite.age': 'Leeftijd',
      'invite.password': 'Wachtwoord',
      'invite.create_btn': 'Account aanmaken',
      'invite.verify_btn': 'Ik heb mijn e-mail geverifieerd — doorgaan',
      'login.title': 'MarwanaOS — Inloggen',
      'login.subtitle': 'Log in met je MarwanaOS-account om door te gaan.',
      'login.email': 'E-mailadres',
      'login.password': 'Wachtwoord',
      'login.submit': 'Inloggen',
      'login.hint': 'Connected-pagina’s delen deze sessie.',
      'share.title': 'MarwanaOS Delen',
      'share.reload': 'Herladen',
      'share.draw': '✎ Tekenen',
      'share.save': 'Opslaan',
      'share.zoom_in': 'Inzoomen',
      'share.zoom_out': 'Uitzoomen',
      'share.zoom_reset': 'Weergave resetten',
      'share.protected_title': 'Beveiligd document',
      'share.password_placeholder': 'Wachtwoord',
      'share.open_btn': 'Openen',
      'share.unavailable_title': 'Niet beschikbaar',
      'share.conflict_title': 'Conflict',
      'share.conflict_reload': 'Nieuwste versie laden',
      'workspaces.title': 'MarwanaOS Workspaces',
      'workspaces.heading': 'MarwanaOS Workspaces',
      'workspaces.signin_sub': 'Log in met je MarwanaOS-account om workspaces te beheren.'
    },
    en: {
      'invite.title': 'MarwanaOS Invitation',
      'invite.loading': 'Loading invitation…',
      'invite.create_sub': 'Create your MarwanaOS account to accept this invitation.',
      'invite.email': 'Email',
      'invite.username': 'Username',
      'invite.display_name': 'Display name',
      'invite.age': 'Age',
      'invite.password': 'Password',
      'invite.create_btn': 'Create account',
      'invite.verify_btn': 'I verified my email — continue',
      'login.title': 'MarwanaOS — Sign in',
      'login.subtitle': 'Sign in with your MarwanaOS account to continue.',
      'login.email': 'Email',
      'login.password': 'Password',
      'login.submit': 'Sign in',
      'login.hint': 'Connected pages share this session.',
      'share.title': 'MarwanaOS Share',
      'share.reload': 'Reload',
      'share.draw': '✎ Draw',
      'share.save': 'Save',
      'share.zoom_in': 'Zoom in',
      'share.zoom_out': 'Zoom out',
      'share.zoom_reset': 'Reset view',
      'share.protected_title': 'Protected document',
      'share.password_placeholder': 'Password',
      'share.open_btn': 'Open',
      'share.unavailable_title': 'Unavailable',
      'share.conflict_title': 'Conflict',
      'share.conflict_reload': 'Reload latest',
      'workspaces.title': 'MarwanaOS Workspaces',
      'workspaces.heading': 'MarwanaOS Workspaces',
      'workspaces.signin_sub': 'Sign in with your MarwanaOS account to manage workspaces.'
    }
  };

  window.__MARWANA_LANG__ = lang;
  window.t = function (key, vars) {
    var table = DICT[lang] || DICT.en;
    var text = Object.prototype.hasOwnProperty.call(table, key) ? table[key] : key;
    if (vars && typeof vars === 'object') {
      text = text.replace(/\{([a-zA-Z0-9_]+)\}/g, function (m, k) {
        return Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : m;
      });
    }
    return text;
  };

  window.applyI18n = function (root) {
    var scope = root || document;
    if (scope === document) {
      var titleKey = document.documentElement.getAttribute('data-i18n-title');
      if (titleKey) document.title = window.t(titleKey);
    }
    scope.querySelectorAll('[data-i18n]').forEach(function (el) {
      el.textContent = window.t(el.getAttribute('data-i18n'));
    });
    scope.querySelectorAll('[data-i18n-placeholder]').forEach(function (el) {
      el.placeholder = window.t(el.getAttribute('data-i18n-placeholder'));
    });
    scope.querySelectorAll('[data-i18n-title]').forEach(function (el) {
      if (el !== document.documentElement) {
        el.title = window.t(el.getAttribute('data-i18n-title'));
      }
    });
  };

  document.addEventListener('DOMContentLoaded', function () {
    window.applyI18n(document);
  });
})();
