import { api, ApiError } from './api.js';

const form = document.getElementById('loginForm');
const username = document.getElementById('username');
const password = document.getElementById('password');
const button = document.getElementById('loginButton');
const buttonLabel = button.querySelector('.button-label');
const errorBox = document.getElementById('loginError');

function setLoading(loading) {
  button.disabled = loading;
  username.disabled = loading;
  password.disabled = loading;
  document.querySelectorAll('[data-demo-username]').forEach(item => { item.disabled = loading; });
  button.classList.toggle('is-loading', loading);
  buttonLabel.textContent = loading ? 'Entrando…' : 'Entrar na demonstração';
  form.setAttribute('aria-busy', String(loading));
}

function showError(message = '') {
  errorBox.textContent = message;
  errorBox.hidden = !message;
}

function friendlyError(error) {
  if (error instanceof ApiError && error.status === 401) return 'Usuário ou senha inválidos. Confira os dados e tente novamente.';
  if (error instanceof ApiError && error.code === 'timeout') return 'O servidor demorou para responder. Tente novamente.';
  return 'Não foi possível entrar agora. Confirme se a aplicação local está em execução.';
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  showError();
  if (!username.value.trim() || !password.value) {
    showError('Informe usuário e senha para continuar.');
    return;
  }

  setLoading(true);
  try {
    await api.login(username.value.trim(), password.value);
    password.value = '';
    window.location.replace('/');
  } catch (error) {
    showError(friendlyError(error));
    password.focus();
    password.select();
  } finally {
    setLoading(false);
  }
});

document.querySelectorAll('[data-demo-username]').forEach(card => {
  card.addEventListener('click', () => {
    username.value = card.dataset.demoUsername;
    password.value = card.dataset.demoPassword;
    form.requestSubmit();
  });
});
