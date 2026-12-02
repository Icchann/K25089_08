// フォームの二重送信（高速連打）抑止と、結果画面の戻るボタン連打防止を担うスクリプト
(function () {
  "use strict";

  const FALLBACK_RANDOM_RADIX = 36;
  const FALLBACK_SLICE_START_INDEX = 2;

  // ブラウザバック（bfcache）復帰時に新しい送信トークンを発行して再プレイ可能にするため生成する
  function createClientToken() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    const timestampPart = Date.now().toString(FALLBACK_RANDOM_RADIX);
    const randomPart = Math.random().toString(FALLBACK_RANDOM_RADIX).slice(FALLBACK_SLICE_START_INDEX);
    return timestampPart + "-" + randomPart;
  }

  // ブラウザバックで入力画面に戻った際、送信中ロックを解除して再度ボタンを押せる状態に戻す
  function resetFormSubmissionState(formElement, refreshToken) {
    delete formElement.dataset.submitting;
    const submitButtons = formElement.querySelectorAll('button[type="submit"], input[type="submit"]');
    submitButtons.forEach(function (button) {
      button.disabled = false;
      button.removeAttribute("aria-busy");
    });

    if (refreshToken) {
      const tokenInput = formElement.querySelector('input[name="submission_token"]');
      if (tokenInput) {
        tokenInput.value = createClientToken();
      }
    }
  }

  // 高速クリックやEnterキー連打による同一フォームの多重POST送信を抑止する
  function attachFormSubmitGuard(formElement) {
    formElement.addEventListener("submit", function (event) {
      if (formElement.dataset.submitting === "true") {
        event.preventDefault();
        return;
      }
      formElement.dataset.submitting = "true";
      const submitButtons = formElement.querySelectorAll('button[type="submit"], input[type="submit"]');
      submitButtons.forEach(function (button) {
        button.disabled = true;
        button.setAttribute("aria-busy", "true");
      });
    });
  }

  // 戻るボタンの高速連打で履歴を複数ページ飛び越えて戻る事象を防ぐ
  function attachHistoryBackGuard(backButton) {
    backButton.addEventListener("click", function (event) {
      event.preventDefault();
      if (backButton.dataset.clicked === "true") {
        return;
      }
      backButton.dataset.clicked = "true";
      backButton.disabled = true;
      window.history.back();
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    const forms = document.querySelectorAll("form");
    forms.forEach(function (formElement) {
      attachFormSubmitGuard(formElement);
    });

    const backButton = document.getElementById("history_back_btn");
    if (backButton) {
      attachHistoryBackGuard(backButton);
    }
  });

  window.addEventListener("pageshow", function (event) {
    const forms = document.querySelectorAll("form");
    forms.forEach(function (formElement) {
      resetFormSubmissionState(formElement, Boolean(event.persisted));
    });
  });
})();
