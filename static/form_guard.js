// フォームの二重送信（高速連打）抑止と、結果画面の戻る操作の即時応答・連打防止を担うスクリプト
(function () {
  "use strict";

  const FALLBACK_RANDOM_RADIX = 36;
  const FALLBACK_SLICE_START_INDEX = 2;
  const PRIMARY_MOUSE_BUTTON = 0;
  const MIN_HISTORY_LENGTH_FOR_BACK = 1;
  const BACK_NAVIGATION_FALLBACK_MS = 400;

  let isGuardInitialized = false;
  let backFallbackTimerId = null;

  // ブラウザバック復帰時に新しい送信トークンを発行して即座に再プレイ可能にするため生成する
  function createClientToken() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    const timestampPart = Date.now().toString(FALLBACK_RANDOM_RADIX);
    const randomPart = Math.random().toString(FALLBACK_RANDOM_RADIX).slice(FALLBACK_SLICE_START_INDEX);
    return timestampPart + "-" + randomPart;
  }

  function clearBackFallbackTimer() {
    if (backFallbackTimerId !== null) {
      window.clearTimeout(backFallbackTimerId);
      backFallbackTimerId = null;
    }
  }

  // 新しいタブで開く操作（Cmd/Ctrl+クリック等）は標準リンク挙動を妨げないため判定する
  function isModifiedOrNonPrimaryClick(event) {
    return (
      event.button !== PRIMARY_MOUSE_BUTTON ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    );
  }

  // bfcache復元だけでなく通常の履歴バックでもトークンを更新できるようナビゲーション種別を判定する
  function isBackForwardNavigation(pageshowEvent) {
    if (pageshowEvent && pageshowEvent.persisted) {
      return true;
    }
    if (!window.performance || typeof window.performance.getEntriesByType !== "function") {
      return false;
    }
    const entries = window.performance.getEntriesByType("navigation");
    return entries.length > 0 && entries[0].type === "back_forward";
  }

  // 直前が入力画面（/janken）のときだけ history.back() で入力内容を保持して戻れるよう判定する
  function canUseHistoryBackToTarget(targetHref) {
    if (!targetHref || window.history.length <= MIN_HISTORY_LENGTH_FOR_BACK || !document.referrer) {
      return false;
    }
    try {
      const targetUrl = new URL(targetHref, window.location.origin);
      const referrerUrl = new URL(document.referrer);
      return referrerUrl.origin === targetUrl.origin && referrerUrl.pathname === targetUrl.pathname;
    } catch (urlParseError) {
      console.warn("Failed to parse URL for back navigation check:", {
        targetHref: targetHref,
        referrer: document.referrer,
        error: urlParseError,
      });
      return false;
    }
  }

  // ブラウザバックで入力画面に戻った際、送信中ロックを解除して再度ボタンを押せる状態に戻す
  function resetFormSubmissionState(formElement, refreshToken) {
    delete formElement.dataset.submitting;
    const submitButtons = formElement.querySelectorAll('button[type="submit"], input[type="submit"]');
    submitButtons.forEach(function (button) {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      button.removeAttribute("aria-disabled");
    });

    if (refreshToken) {
      const tokenInput = formElement.querySelector('input[name="submission_token"]');
      if (tokenInput) {
        tokenInput.value = createClientToken();
      }
    }
  }

  function resetHistoryBackState(backControl) {
    clearBackFallbackTimer();
    if (!backControl) {
      return;
    }
    delete backControl.dataset.clicked;
    backControl.removeAttribute("aria-disabled");
  }

  // ネイティブ disabled を使うと同一カーソル位置のまま遷移した際にヒットテストが阻害されるため、
  // dataset と aria 属性のみで視覚的・論理的に多重POST送信を抑止する
  function attachFormSubmitGuard(formElement) {
    formElement.addEventListener("submit", function (event) {
      if (formElement.dataset.submitting === "true") {
        event.preventDefault();
        return;
      }
      formElement.dataset.submitting = "true";
      const submitButtons = formElement.querySelectorAll('button[type="submit"], input[type="submit"]');
      submitButtons.forEach(function (button) {
        button.setAttribute("aria-busy", "true");
        button.setAttribute("aria-disabled", "true");
      });
    });
  }

  // 戻る連打による複数ページ飛び越しを防ぎつつ、history.back() 空振り時も確実に遷移させる
  function attachHistoryBackGuard(backControl) {
    backControl.addEventListener("click", function (event) {
      if (isModifiedOrNonPrimaryClick(event)) {
        return;
      }
      if (backControl.dataset.clicked === "true") {
        event.preventDefault();
        return;
      }

      const fallbackHref = backControl.getAttribute("href") || "/janken";
      backControl.dataset.clicked = "true";
      backControl.setAttribute("aria-disabled", "true");

      if (!canUseHistoryBackToTarget(fallbackHref)) {
        // 直前が入力画面でない場合は標準リンク遷移に任せ、万一中断された場合のみロックを戻す
        backFallbackTimerId = window.setTimeout(function () {
          resetHistoryBackState(backControl);
        }, BACK_NAVIGATION_FALLBACK_MS);
        return;
      }

      event.preventDefault();
      window.history.back();

      // 遷移直後のタイミング競合等で history.back() が完了しなかった場合の永久ロックを防ぐ
      backFallbackTimerId = window.setTimeout(function () {
        if (document.visibilityState === "visible") {
          resetHistoryBackState(backControl);
          window.location.assign(fallbackHref);
        }
      }, BACK_NAVIGATION_FALLBACK_MS);
    });
  }

  function initializeGuards() {
    if (isGuardInitialized) {
      return;
    }
    isGuardInitialized = true;

    const forms = document.querySelectorAll("form");
    forms.forEach(function (formElement) {
      attachFormSubmitGuard(formElement);
    });

    const backControl = document.getElementById("history_back_btn");
    if (backControl) {
      attachHistoryBackGuard(backControl);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeGuards);
  } else {
    initializeGuards();
  }

  window.addEventListener("pagehide", function () {
    clearBackFallbackTimer();
  });

  window.addEventListener("pageshow", function (event) {
    const shouldRefreshToken = isBackForwardNavigation(event);
    const forms = document.querySelectorAll("form");
    forms.forEach(function (formElement) {
      resetFormSubmissionState(formElement, shouldRefreshToken);
    });

    const backControl = document.getElementById("history_back_btn");
    resetHistoryBackState(backControl);
  });
})();
