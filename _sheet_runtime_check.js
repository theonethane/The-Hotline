
    window.addEventListener("DOMContentLoaded", function () {
      const body = document.body;
      const root = document.documentElement;
      const themeStorageKey = "altimit-theme";
      if (!Array.isArray(window.__altimitDebugErrors)) {
        window.__altimitDebugErrors = [];
      }
      const captureDebugError = function (context, error) {
        try {
          const message = String(
            (error && (error.stack || error.message))
            || error
            || 'Unknown error'
          );
          const entry = String(context || 'runtime') + ': ' + message;
          window.__altimitDebugErrors.push(entry);
          const trimmed = window.__altimitDebugErrors.slice(-12);
          document.documentElement.setAttribute('data-altimit-debug-errors', trimmed.join(' || '));
        } catch (_captureError) {}
      };
      const cloneValue = function (value) {
        try {
          return JSON.parse(JSON.stringify(value));
        } catch (error) {
          return value;
        }
      };
      const scheduleDossierStatePersist = function (characterName, section, payload, options) {
        const name = String(characterName || '').trim();
        const targetSection = String(section || '').trim();
        if (!name || !targetSection) {
          return;
        }
        const config = options && typeof options === 'object' ? options : {};
        const manage = !!config.manage;
        const immediate = !!config.immediate;
        const delay = Math.max(0, parseInt(config.delay ?? 220, 10) || 0);
        if (!window.__altimitDossierPersistTimers) {
          window.__altimitDossierPersistTimers = {};
        }
        if (!window.__altimitDossierPersistPending) {
          window.__altimitDossierPersistPending = {};
        }
        const timerKey = name + '::' + targetSection;
        window.__altimitDossierPersistPending[timerKey] = {
          name: name,
          section: targetSection,
          manage: manage,
          payload: payload,
        };
        const queueWrite = function (useBeacon) {
          const pending = window.__altimitDossierPersistPending[timerKey];
          if (!pending) {
            return;
          }
          const requestBody = JSON.stringify({
            name: pending.name,
            section: pending.section,
            manage: pending.manage,
            payload: pending.payload
          });
          try {
            if (useBeacon && navigator && typeof navigator.sendBeacon === 'function') {
              const blob = new Blob([requestBody], { type: 'application/json' });
              navigator.sendBeacon('/directory/state', blob);
            } else {
              fetch('/directory/state', {
                method: 'POST',
                credentials: 'same-origin',
                keepalive: !!useBeacon,
                headers: {
                  'Content-Type': 'application/json',
                  'X-Requested-With': 'AltimitStateWrite'
                },
                body: requestBody
              }).catch(function (error) {
                captureDebugError('persist:' + targetSection, error);
              });
            }
          } catch (error) {
            captureDebugError('persist:' + targetSection, error);
          }
        };
        if (!window.__altimitFlushDossierState) {
          window.__altimitFlushDossierState = function (useBeacon) {
            const timers = window.__altimitDossierPersistTimers || {};
            const pendingMap = window.__altimitDossierPersistPending || {};
            Object.keys(timers).forEach(function (key) {
              window.clearTimeout(timers[key]);
              delete timers[key];
            });
            Object.keys(pendingMap).forEach(function (key) {
              const pending = pendingMap[key];
              if (!pending) {
                return;
              }
              try {
                const requestBody = JSON.stringify({
                  name: pending.name,
                  section: pending.section,
                  manage: pending.manage,
                  payload: pending.payload
                });
                if (useBeacon && navigator && typeof navigator.sendBeacon === 'function') {
                  navigator.sendBeacon('/directory/state', new Blob([requestBody], { type: 'application/json' }));
                } else {
                  fetch('/directory/state', {
                    method: 'POST',
                    credentials: 'same-origin',
                    keepalive: !!useBeacon,
                    headers: {
                      'Content-Type': 'application/json',
                      'X-Requested-With': 'AltimitStateWrite'
                    },
                    body: requestBody
                  }).catch(function (error) {
                    captureDebugError('persist-flush:' + pending.section, error);
                  });
                }
              } catch (error) {
                captureDebugError('persist-flush:' + pending.section, error);
              }
            });
          };
          window.addEventListener('pagehide', function () {
            try {
              window.__altimitFlushDossierState(true);
            } catch (error) {
              captureDebugError('pagehide-flush', error);
            }
          });
          document.addEventListener('visibilitychange', function () {
            if (document.visibilityState !== 'hidden') {
              return;
            }
            try {
              window.__altimitFlushDossierState(true);
            } catch (error) {
              captureDebugError('visibility-flush', error);
            }
          });
        }
        if (window.__altimitDossierPersistTimers[timerKey]) {
          window.clearTimeout(window.__altimitDossierPersistTimers[timerKey]);
          delete window.__altimitDossierPersistTimers[timerKey];
        }
        if (immediate) {
          queueWrite(false);
          return;
        }
        window.__altimitDossierPersistTimers[timerKey] = window.setTimeout(function () {
          delete window.__altimitDossierPersistTimers[timerKey];
          queueWrite(false);
        }, delay);
      };
      window.addEventListener('error', function (event) {
        captureDebugError('window.error', event && (event.error || event.message));
      });
      window.addEventListener('unhandledrejection', function (event) {
        captureDebugError('window.unhandledrejection', event && event.reason);
      });
      const layoutStorageKey = "altimit-layout";
      const themeChoices = {
        azure_sync: { label: "AZURE_SYNC" },
        white_wolf: { label: "WHITE_WOLF" },
        aida_corrupt: { label: "AIDA_CORRUPT" },
        sign_vintage: { label: "SIGN_VINTAGE" },
      };
      const layoutChoices = {
        standard_grid: { label: "STANDARD_GRID", banner: "Standard Grid" },
        side_rail: { label: "SIDE_RAIL", banner: "Side Rail" },
        bento_tiles: { label: "BENTO_TILES", banner: "Bento Tiles" },
        core_only: { label: "CORE_ONLY", banner: "Core Only" },
      };
      const updateThemeUi = function (themeId) {
        document.querySelectorAll("[data-theme-choice]").forEach(function (button) {
          const active = button.getAttribute("data-theme-choice") === themeId;
          button.classList.toggle("active", active);
          button.setAttribute("aria-pressed", active ? "true" : "false");
        });
        const readout = document.querySelector("[data-theme-readout]");
        if (readout) {
          readout.textContent = (themeChoices[themeId] || themeChoices.sign_vintage).label;
        }
      };
      const updateLayoutUi = function (layoutId) {
        document.querySelectorAll("[data-layout-choice]").forEach(function (button) {
          const active = button.getAttribute("data-layout-choice") === layoutId;
          button.classList.toggle("active", active);
          button.setAttribute("aria-pressed", active ? "true" : "false");
        });
        const layoutMeta = layoutChoices[layoutId] || layoutChoices.standard_grid;
        const readout = document.querySelector("[data-layout-readout]");
        if (readout) {
          readout.textContent = layoutMeta.label;
        }
        const banner = document.querySelector("[data-layout-banner]");
        if (banner) {
          banner.textContent = "[ Central-Hub // " + layoutMeta.banner + " ]";
        }
      };
      const applyTheme = function (themeId, persist) {
        const resolved = themeChoices[themeId] ? themeId : "sign_vintage";
        body.setAttribute("data-theme", resolved);
        root.setAttribute("data-theme", resolved);
        updateThemeUi(resolved);
        if (persist) {
          try {
            window.localStorage.setItem(themeStorageKey, resolved);
          } catch (error) {}
        }
      };
      const applyLayout = function (layoutId, persist) {
        const resolved = layoutChoices[layoutId] ? layoutId : "standard_grid";
        body.setAttribute("data-layout", resolved);
        updateLayoutUi(resolved);
        if (persist) {
          try {
            window.localStorage.setItem(layoutStorageKey, resolved);
          } catch (error) {}
        }
      };
      try {
        applyTheme(window.localStorage.getItem(themeStorageKey) || body.getAttribute("data-theme") || "sign_vintage", false);
      } catch (error) {
        applyTheme(body.getAttribute("data-theme") || "sign_vintage", false);
      }
      try {
        applyLayout(window.localStorage.getItem(layoutStorageKey) || body.getAttribute("data-layout") || "standard_grid", false);
      } catch (error) {
        applyLayout(body.getAttribute("data-layout") || "standard_grid", false);
      }
      document.querySelectorAll("[data-theme-choice]").forEach(function (button) {
        button.addEventListener("click", function () {
          applyTheme(button.getAttribute("data-theme-choice") || "sign_vintage", true);
        });
      });
      document.querySelectorAll("[data-layout-choice]").forEach(function (button) {
        button.addEventListener("click", function () {
          applyLayout(button.getAttribute("data-layout-choice") || "standard_grid", true);
        });
      });

      const globalTooltip = (function () {
        const existing = document.querySelector('.global-tooltip-popout');
        if (existing) {
          return existing;
        }
        const tooltip = document.createElement("div");
        tooltip.className = "global-tooltip-popout";
        document.body.appendChild(tooltip);
        return tooltip;
      })();
      document.body.classList.add('tooltip-system-ready');
      let tooltipShowTimer = null;
      const showTooltip = function (anchor) {
        const tip = anchor.querySelector('.tooltip-popout');
        const html = tip ? tip.innerHTML.trim() : '';
        const text = tip ? tip.textContent.trim() : '';
        if (!text) {
          return;
        }
        anchor.setAttribute('data-tooltip-active', 'true');
        globalTooltip.innerHTML = html;
        const rect = anchor.getBoundingClientRect();
        const margin = 12;
        const tooltipWidth = Math.min(360, Math.max(240, Math.round(window.innerWidth * 0.22)));
        globalTooltip.style.width = tooltipWidth + 'px';
        globalTooltip.style.left = '-9999px';
        globalTooltip.style.top = '-9999px';
        globalTooltip.classList.add('visible');
        let left = rect.left;
        if (left + tooltipWidth > window.innerWidth - margin) {
          left = window.innerWidth - tooltipWidth - margin;
        }
        if (left < margin) {
          left = margin;
        }
        globalTooltip.style.left = left + 'px';
        const tipRect = globalTooltip.getBoundingClientRect();
        const roomAbove = rect.top - margin;
        const roomBelow = window.innerHeight - rect.bottom - margin;
        const prefersAbove = roomAbove >= tipRect.height + 10;
        let top = prefersAbove
          ? rect.top - tipRect.height - 10
          : rect.bottom + 10;
        if (!prefersAbove && roomBelow < tipRect.height + 10 && roomAbove > roomBelow) {
          top = Math.max(margin, rect.top - tipRect.height - 10);
        }
        if (top + tipRect.height > window.innerHeight - margin) {
          top = window.innerHeight - tipRect.height - margin;
        }
        if (top < margin) {
          top = margin;
        }
        globalTooltip.style.top = top + 'px';
      };
      const hideTooltip = function () {
        if (tooltipShowTimer) {
          window.clearTimeout(tooltipShowTimer);
          tooltipShowTimer = null;
        }
        document.querySelectorAll('.tooltip-anchor[data-tooltip-active="true"]').forEach(function (anchor) {
          anchor.removeAttribute('data-tooltip-active');
        });
        globalTooltip.classList.remove('visible');
      };
      const queueTooltip = function (anchor) {
        if (tooltipShowTimer) {
          window.clearTimeout(tooltipShowTimer);
        }
        tooltipShowTimer = window.setTimeout(function () {
          tooltipShowTimer = null;
          showTooltip(anchor);
        }, 250);
      };
      const abilityDetailsOverlay = document.querySelector('[data-ability-details-overlay]');
      const abilityDetailsBody = abilityDetailsOverlay ? abilityDetailsOverlay.querySelector('[data-ability-details-body]') : null;
      const abilityDetailsSubmit = abilityDetailsOverlay ? abilityDetailsOverlay.querySelector('[data-ability-details-submit]') : null;
      const abilityDetailsCancel = abilityDetailsOverlay ? abilityDetailsOverlay.querySelector('[data-ability-details-cancel]') : null;
      let activeAbilityDetailsPayload = null;
      let activeAbilityDetailsShell = null;
      let activeAbilityDetailsOriginal = '';
      const setAbilityDetailTriggerState = function (expanded) {
        document.querySelectorAll('[data-ability-details-trigger]').forEach(function (trigger) {
          trigger.setAttribute('aria-expanded', expanded ? 'true' : 'false');
        });
      };
      const closeAbilityDetails = function () {
        if (!abilityDetailsOverlay) {
          return;
        }
        abilityDetailsOverlay.classList.remove('open');
        activeAbilityDetailsPayload = null;
        activeAbilityDetailsShell = null;
        activeAbilityDetailsOriginal = '';
        setAbilityDetailTriggerState(false);
      };
      const openAbilityDetails = function (text, payloadNode, ownerShell, editable) {
        if (!abilityDetailsOverlay || !abilityDetailsBody) {
          return;
        }
        activeAbilityDetailsPayload = payloadNode || null;
        activeAbilityDetailsShell = ownerShell || null;
        activeAbilityDetailsOriginal = normalizeMultilineText(text || '') || 'No additional ability notes were listed.';
        abilityDetailsBody.value = activeAbilityDetailsOriginal;
        abilityDetailsBody.readOnly = !editable;
        if (abilityDetailsSubmit) {
          abilityDetailsSubmit.hidden = !editable;
        }
        if (abilityDetailsCancel) {
          abilityDetailsCancel.textContent = editable ? 'Cancel' : 'Close';
        }
        abilityDetailsOverlay.classList.add('open');
        setAbilityDetailTriggerState(true);
        if (editable) {
          window.setTimeout(function () {
            try {
              abilityDetailsBody.focus();
              abilityDetailsBody.setSelectionRange(abilityDetailsBody.value.length, abilityDetailsBody.value.length);
            } catch (error) {}
          }, 10);
        }
      };
      window.__altimitOpenAbilityDetailsFromButton = function (button) {
        if (!button) {
          return false;
        }
        const abilityCard = button.closest('.ability-card');
        const payload = abilityCard ? abilityCard.querySelector('.ability-details-payload') : null;
        const ownerShell = button.closest('[data-character-editor-shell]');
        const editable = !!(payload && String(payload.getAttribute('data-ability-details-editable') || '').trim().toLowerCase() === 'true');
        openAbilityDetails(payload ? payload.textContent.trim() : '', payload, ownerShell, editable);
        return false;
      };
      if (abilityDetailsBody && !abilityDetailsBody.dataset.bound) {
        abilityDetailsBody.dataset.bound = 'true';
        abilityDetailsBody.addEventListener('keydown', function (event) {
          if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && abilityDetailsSubmit && !abilityDetailsBody.readOnly) {
            event.preventDefault();
            abilityDetailsSubmit.click();
          }
        });
      }
      if (abilityDetailsOverlay && !abilityDetailsOverlay.dataset.bound) {
        abilityDetailsOverlay.dataset.bound = 'true';
        abilityDetailsOverlay.addEventListener('click', function (event) {
          if (event.target === abilityDetailsOverlay || event.target.closest('[data-ability-details-close]')) {
            closeAbilityDetails();
          }
        });
      }
      if (abilityDetailsCancel && !abilityDetailsCancel.dataset.bound) {
        abilityDetailsCancel.dataset.bound = 'true';
        abilityDetailsCancel.addEventListener('click', function () {
          if (abilityDetailsBody && !abilityDetailsBody.readOnly) {
            abilityDetailsBody.value = activeAbilityDetailsOriginal || 'No additional ability notes were listed.';
          }
          closeAbilityDetails();
        });
      }
      if (abilityDetailsSubmit && !abilityDetailsSubmit.dataset.bound) {
        abilityDetailsSubmit.dataset.bound = 'true';
        abilityDetailsSubmit.addEventListener('click', function () {
          if (!abilityDetailsBody || abilityDetailsBody.readOnly) {
            closeAbilityDetails();
            return;
          }
          const nextText = normalizeMultilineText(abilityDetailsBody.value || '') || 'No additional ability notes were listed.';
          if (activeAbilityDetailsPayload) {
            activeAbilityDetailsPayload.textContent = nextText;
          }
          if (activeAbilityDetailsShell && typeof activeAbilityDetailsShell.__saveAbilityDetailsText === 'function') {
            activeAbilityDetailsShell.__saveAbilityDetailsText(nextText);
          }
          closeAbilityDetails();
        });
      }
      if (!window.__altimitAbilityDetailsEscapeBound) {
        window.__altimitAbilityDetailsEscapeBound = true;
        window.addEventListener('keydown', function (event) {
          if (event.key === 'Escape' && abilityDetailsOverlay && abilityDetailsOverlay.classList.contains('open')) {
            closeAbilityDetails();
          }
        });
      }
      const recordEditorOverlay = document.querySelector('[data-record-editor-overlay]');
      const recordEditorTitle = recordEditorOverlay ? recordEditorOverlay.querySelector('[data-record-editor-title]') : null;
      const recordEditorBody = recordEditorOverlay ? recordEditorOverlay.querySelector('[data-record-editor-body]') : null;
      let recordEditorRender = null;
      const closeRecordEditor = function () {
        if (!recordEditorOverlay) {
          return;
        }
        recordEditorOverlay.classList.remove('open');
        recordEditorRender = null;
      };
      const openRecordEditor = function (title, renderer) {
        if (!recordEditorOverlay || !recordEditorTitle || !recordEditorBody) {
          return;
        }
        recordEditorTitle.textContent = title || 'Edit Record';
        recordEditorRender = renderer || null;
        recordEditorBody.innerHTML = '';
        if (recordEditorRender) {
          try {
            recordEditorRender(recordEditorBody);
          } catch (error) {
            captureDebugError('openRecordEditor:' + String(title || 'record'), error);
            recordEditorBody.innerHTML = '<div class="manual-prose">Unable to open this editor right now.</div>';
          }
          const footnote = document.createElement('div');
          footnote.className = 'record-editor-footnote';
          footnote.textContent = 'All changes will be recorded in the Changelog for review.';
          recordEditorBody.appendChild(footnote);
        }
          recordEditorOverlay.classList.add('open');
        };
      window.__altimitOpenRecordEditorFromButton = function (button) {
        if (!button) {
          return false;
        }
        const shell = button.closest('[data-character-editor-shell]')
          || document.querySelector('[data-character-editor-shell]');
        if (!shell) {
          return false;
        }
        const editorMode = button.getAttribute('data-record-editor-open') || '';
        shell.dataset.pendingRecordEditorMode = editorMode;
        const tryOpen = function (remaining) {
          if (typeof shell.__openCharacterRecordEditor === 'function') {
            shell.dataset.pendingRecordEditorMode = '';
            shell.__openCharacterRecordEditor(editorMode);
            return true;
          }
          if (remaining <= 0) {
            return false;
          }
          window.setTimeout(function () {
            tryOpen(remaining - 1);
          }, 35);
          return false;
        };
        if (typeof shell.__openCharacterRecordEditor !== 'function'
          && typeof window.__altimitInitCharacterEditorShell === 'function') {
          shell.dataset.characterEditorBound = '';
          try {
            window.__altimitInitCharacterEditorShell(shell);
          } catch (error) {
            captureDebugError('recordEditorButtonInit', error);
          }
        }
        tryOpen(120);
        return false;
      };
      if (recordEditorOverlay && !recordEditorOverlay.dataset.bound) {
        recordEditorOverlay.dataset.bound = 'true';
        recordEditorOverlay.addEventListener('click', function (event) {
          if (event.target === recordEditorOverlay || event.target.closest('[data-record-editor-close]')) {
            closeRecordEditor();
          }
        });
      }
      if (!window.__altimitRecordEditorEscapeBound) {
        window.__altimitRecordEditorEscapeBound = true;
        window.addEventListener('keydown', function (event) {
          if (event.key === 'Escape' && recordEditorOverlay && recordEditorOverlay.classList.contains('open')) {
            closeRecordEditor();
          }
        });
      }
      const escapeHtml = function (value) {
        return String(value == null ? '' : value)
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;')
          .replace(/'/g, '&#39;');
      };
      const readEditableNodeValue = function (node) {
        if (!node) {
          return '';
        }
        return 'value' in node
          ? String(node.value == null ? '' : node.value)
          : String(node.innerText || node.textContent || '');
      };
      const writeEditableNodeValue = function (node, value) {
        if (!node) {
          return;
        }
        const nextValue = String(value == null ? '' : value);
        if ('value' in node) {
          node.value = nextValue;
        } else {
          node.textContent = nextValue;
        }
      };
      const collapseEditableSelectionToEnd = function (node) {
        if (node && 'setSelectionRange' in node) {
          try {
            const length = String(node.value || '').length;
            node.setSelectionRange(length, length);
          } catch (error) {}
          return;
        }
        try {
          const selection = window.getSelection();
          if (!selection) {
            return;
          }
          const range = document.createRange();
          range.selectNodeContents(node);
          range.collapse(false);
          selection.removeAllRanges();
          selection.addRange(range);
        } catch (error) {}
      };
      const changelogStorageKey = function (characterKey) {
        return 'altimit-changelog::' + (characterKey || 'unknown');
      };
      const normalizeChangelogDetails = function (details) {
        if (Array.isArray(details)) {
          return details
            .map(function (entry) { return String(entry == null ? '' : entry).trim(); })
            .filter(Boolean);
        }
        const text = String(details == null ? '' : details).trim();
        return text ? [text] : [];
      };
      const normalizeChangelogEntry = function (entry) {
        const summary = String(entry && entry.summary || '').trim();
        const details = normalizeChangelogDetails(entry && entry.details);
        if (!summary) {
          return null;
        }
        return {
          summary: summary,
          details: details,
          timestamp: String(entry && entry.timestamp || new Date().toISOString()),
        };
      };
      const readCharacterChangelog = function (characterKey) {
        try {
          const raw = window.localStorage.getItem(changelogStorageKey(characterKey));
          if (!raw) {
            const fallbackNode = document.querySelector('[data-character-changelog-state]');
            if (!fallbackNode) {
              return [];
            }
            const fallbackPayload = JSON.parse(fallbackNode.textContent || '[]');
            return Array.isArray(fallbackPayload) ? fallbackPayload : [];
          }
          const payload = JSON.parse(raw);
          if (!Array.isArray(payload)) {
            return [];
          }
          return payload
            .map(normalizeChangelogEntry)
            .filter(Boolean);
        } catch (error) {
          return [];
        }
      };
      const writeCharacterChangelog = function (characterKey, entries) {
        try {
          window.localStorage.setItem(changelogStorageKey(characterKey), JSON.stringify(entries));
        } catch (error) {}
      };
      const formatChangelogTimestamp = function (timestamp) {
        try {
          const date = new Date(timestamp);
          if (Number.isNaN(date.getTime())) {
            return '';
          }
          return date.toLocaleString(undefined, {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: 'numeric',
            minute: '2-digit',
          });
        } catch (error) {
          return '';
        }
      };
      const renderChangelogHtml = function (entries, canManage) {
        const controls = canManage
          ? '<div class="changelog-controls"><button class="btn secondary changelog-clear-btn" type="button" data-changelog-clear>Clear Changelog</button></div>'
          : '';
        if (!entries.length) {
          return controls + '<p class="manual-prose">No build changes have been logged yet.</p>';
        }
        return controls + entries.map(function (entry, index) {
          const details = normalizeChangelogDetails(entry.details);
          return '<article class="changelog-entry">'
            + (canManage ? '<button class="changelog-entry-delete" type="button" data-changelog-delete="' + String(index) + '" aria-label="Delete changelog entry">×</button>' : '')
            + '<div class="changelog-entry-header">'
            + '<div class="changelog-entry-title">' + escapeHtml(entry.summary || 'Build Update') + '</div>'
            + '<div class="changelog-entry-date">' + escapeHtml(formatChangelogTimestamp(entry.timestamp || '')) + '</div>'
            + '</div>'
            + (details.length
              ? '<ul class="changelog-entry-details">' + details.map(function (detail) {
                  return '<li>' + escapeHtml(detail) + '</li>';
                }).join('') + '</ul>'
              : '')
            + '</article>';
        }).join('');
      };
      const appendCharacterChangelog = function (characterKey, entries) {
        const normalized = (Array.isArray(entries) ? entries : [entries])
          .map(normalizeChangelogEntry)
          .filter(Boolean);
        if (!normalized.length) {
          return readCharacterChangelog(characterKey);
        }
        const nextEntries = normalized.concat(readCharacterChangelog(characterKey)).slice(0, 200);
        writeCharacterChangelog(characterKey, nextEntries);
        const ownerShell = document.querySelector('[data-character-editor-shell][data-character-name="' + CSS.escape(characterKey) + '"]');
        const manageMode = !!(ownerShell && String(ownerShell.getAttribute('data-character-manage-mode') || '').trim().toLowerCase() === 'true');
        scheduleDossierStatePersist(characterKey, 'changelog', nextEntries, { manage: manageMode, delay: 120 });
        document.querySelectorAll('[data-character-editor-shell]').forEach(function (shell) {
          if ((shell.getAttribute('data-character-name') || 'unknown') === characterKey && typeof shell.__applyChangelog === 'function') {
            shell.__applyChangelog();
          }
        });
        return nextEntries;
      };
      const initCharacterEditorShell = function (shell) {
        if (!shell) {
          return;
        }
        if (shell.dataset.characterEditorBound === 'true' && typeof shell.__openCharacterRecordEditor === 'function') {
          return;
        }
        if (shell.dataset.characterEditorInitializing === 'true') {
          return;
        }
        shell.dataset.characterEditorInitializing = 'true';
        try {
        const parseStateNode = function () {
          const node = shell.querySelector('[data-character-editor-state]');
          if (!node) {
            return {};
          }
          try {
            return JSON.parse(node.textContent || '') || {};
          } catch (error) {
            return {};
          }
        };
        const characterName = shell.getAttribute('data-character-name') || 'unknown';
        const manageMode = String(shell.getAttribute('data-character-manage-mode') || '').trim().toLowerCase() === 'true';
        const sheetEditable = String(shell.getAttribute('data-character-editable') || '').trim().toLowerCase() === 'true';
        const changelogManage = String(shell.getAttribute('data-character-changelog-manage') || '').trim().toLowerCase() === 'true';
        const storageKey = 'altimit-character-editor::' + characterName;
        const initialState = parseStateNode();
        let savedState = {};
        try {
          const raw = window.localStorage.getItem(storageKey);
          savedState = raw ? JSON.parse(raw) || {} : {};
        } catch (error) {
          savedState = {};
        }
        const savedEditorFlags = savedState && typeof savedState.editorFlags === 'object' && savedState.editorFlags ? savedState.editorFlags : {};
        const initialEditorFlags = initialState && typeof initialState.editorFlags === 'object' && initialState.editorFlags ? initialState.editorFlags : {};
        const cloneValue = function (value) {
          try {
            return JSON.parse(JSON.stringify(value));
          } catch (error) {
            return value;
          }
        };
        const normalizeTextValue = function (value) {
          return String(value == null ? '' : value).trim();
        };
        const normalizeMultilineText = function (value) {
          return String(value == null ? '' : value)
            .replace(/\r\n/g, '\n')
            .replace(/\r/g, '\n')
            .trim();
        };
        const normalizeSingleLineText = function (value) {
          return String(value == null ? '' : value)
            .replace(/[\r\n]+/g, ' ')
            .replace(/\s{2,}/g, ' ')
            .trim();
        };
        const normalizeJournalSections = function (raw) {
          const sourceSections = raw && Array.isArray(raw.sections) ? raw.sections : [];
          const sections = sourceSections.map(function (entry, index) {
            const title = normalizeSingleLineText(entry && entry.title || '') || (index === 0 ? 'Default' : ('Section ' + String(index + 1)));
            return {
              title: title,
              left: normalizeMultilineText(entry && entry.left || ''),
              right: normalizeMultilineText(entry && entry.right || ''),
            };
          });
          if (!sections.length) {
            sections.push({ title: 'Default', left: '', right: '' });
          }
          const active = Math.max(0, Math.min(sections.length - 1, parseInt(raw && raw.active || 0, 10) || 0));
          return {
            sections: sections,
            active: active,
          };
        };
        const state = {
          personal: Object.assign({}, savedState.personal || {}, initialState.personal || {}),
          image: String(initialState.image ?? savedState.image ?? '').trim(),
          ability: Object.assign({}, savedState.ability || {}, initialState.ability || {}),
          ranks: {
            ability: parseInt(((initialState.ranks || {}).ability ?? (savedState.ranks || {}).ability ?? 0), 10) || 0,
            total: parseInt(((initialState.ranks || {}).total ?? (savedState.ranks || {}).total ?? 0), 10) || 0,
            skills: Object.assign({}, (savedState.ranks || {}).skills || {}, (initialState.ranks || {}).skills || {}),
          },
          outlooks: Array.isArray(initialState.outlooks)
            ? initialState.outlooks.slice()
            : ((savedEditorFlags.outlooksEdited && Array.isArray(savedState.outlooks)) ? savedState.outlooks.slice() : []),
          boons: Array.isArray(initialState.boons)
            ? initialState.boons.slice()
            : ((savedEditorFlags.boonsEdited && Array.isArray(savedState.boons)) ? savedState.boons.slice() : []),
          attributes: Object.assign({}, savedState.attributes || {}, initialState.attributes || {}),
          structured: Object.assign({}, savedState.structured || {}, initialState.structured || {}),
          techniques: Array.isArray(initialState.techniques) ? initialState.techniques.slice() : (Array.isArray(savedState.techniques) ? savedState.techniques.slice() : []),
          structuredDynamic: Object.assign({}, savedState.structuredDynamic || {}, initialState.structured_dynamic || {}),
          selectedOptions: Object.assign({}, savedState.selectedOptions || {}, initialState.selected_options || {}),
          journal: normalizeJournalSections(savedState.journal || initialState.journal || {}),
          editorFlags: Object.assign({}, savedEditorFlags, initialEditorFlags),
        };
        try {
          window.localStorage.setItem(storageKey, JSON.stringify(state));
        } catch (error) {}
        const skillMeta = Array.isArray(initialState.rank_rows) ? initialState.rank_rows : [];
        const outlookOptions = Array.isArray(initialState.outlook_options) ? initialState.outlook_options : [];
        const outlookBlurbs = initialState.outlook_blurbs || {};
        const boonCatalog = initialState.boon_catalog || {};
        const outlookLimit = Math.max(1, Math.min(2, parseInt(initialState.outlook_limit || '1', 10) || 1));
        const structuredMeta = Array.isArray(initialState.structured_rows) ? initialState.structured_rows : [];
        const techniqueCatalog = Array.isArray(initialState.technique_catalog) ? initialState.technique_catalog : [];
        const resourceCatalog = initialState.resource_catalog && typeof initialState.resource_catalog === 'object' ? initialState.resource_catalog : {};
        const variantCatalog = initialState.variant_catalog && typeof initialState.variant_catalog === 'object' ? initialState.variant_catalog : {};
        const stanceCatalog = initialState.stance_catalog && typeof initialState.stance_catalog === 'object' ? initialState.stance_catalog : {};
        const attributeRoleMap = initialState.attribute_roles && typeof initialState.attribute_roles === 'object' ? initialState.attribute_roles : {};
        const techniqueLevelCap = Math.max(0, parseInt(initialState.technique_level_cap || '5', 10) || 5);
        const createEmptyAdvancementEffects = function () {
          return {
            characterRanks: 0,
            techniqueLevels: 0,
            highestAttribute: 0,
            outlooks: 0,
            boons: 0,
            roleAttributes: {
              primary: 0,
              secondary: 0,
              tertiary: 0,
            },
            attributes: {
              body: 0,
              talent: 0,
              spirit: 0,
              mind: 0,
            },
          };
        };
        const normalizeAdvancementEffects = function (raw) {
          const base = createEmptyAdvancementEffects();
          const source = raw && typeof raw === 'object' ? raw : {};
          base.characterRanks = Math.max(0, parseInt(source.characterRanks || '0', 10) || 0);
          base.techniqueLevels = Math.max(0, parseInt(source.techniqueLevels || '0', 10) || 0);
          base.highestAttribute = parseInt(source.highestAttribute || '0', 10) || 0;
          base.outlooks = parseInt(source.outlooks || '0', 10) || 0;
          base.boons = parseInt(source.boons || '0', 10) || 0;
          const roleAttrs = source.roleAttributes && typeof source.roleAttributes === 'object' ? source.roleAttributes : {};
          ['primary', 'secondary', 'tertiary'].forEach(function (key) {
            base.roleAttributes[key] = parseInt(roleAttrs[key] || '0', 10) || 0;
          });
          const attrs = source.attributes && typeof source.attributes === 'object' ? source.attributes : {};
          ['body', 'talent', 'spirit', 'mind'].forEach(function (key) {
            base.attributes[key] = parseInt(attrs[key] || '0', 10) || 0;
          });
          return base;
        };
        let advancementEffects = {
          current: createEmptyAdvancementEffects(),
          initial: createEmptyAdvancementEffects(),
        };
        const advancementDelta = function () {
          const current = normalizeAdvancementEffects((advancementEffects || {}).current);
          const initial = normalizeAdvancementEffects((advancementEffects || {}).initial);
          return {
            characterRanks: current.characterRanks - initial.characterRanks,
            techniqueLevels: current.techniqueLevels - initial.techniqueLevels,
            highestAttribute: current.highestAttribute - initial.highestAttribute,
            outlooks: current.outlooks - initial.outlooks,
            boons: current.boons - initial.boons,
            roleAttributes: {
              primary: current.roleAttributes.primary - initial.roleAttributes.primary,
              secondary: current.roleAttributes.secondary - initial.roleAttributes.secondary,
              tertiary: current.roleAttributes.tertiary - initial.roleAttributes.tertiary,
            },
            attributes: {
              body: current.attributes.body - initial.attributes.body,
              talent: current.attributes.talent - initial.attributes.talent,
              spirit: current.attributes.spirit - initial.attributes.spirit,
              mind: current.attributes.mind - initial.attributes.mind,
            },
          };
        };
        const currentRankTotalCap = function () {
          const boonBonus = currentBoonRankBonuses();
          return Math.max(0, (parseInt(state.ranks.total || '0', 10) || 0) + advancementDelta().characterRanks + boonBonus.total);
        };
        const currentAbilityRankMinimum = function () {
          return Math.max(0, 4 + currentBoonRankBonuses().ability);
        };
        const currentSkillRankMinimum = function () {
          return 4;
        };
        const currentTechniqueLevelCap = function () {
          return Math.max(0, techniqueLevelCap + advancementDelta().techniqueLevels);
        };
        const currentOutlookLimit = function () {
          return Math.max(1, Math.min(2, outlookLimit + advancementDelta().outlooks));
        };
        const derivedAttributeValues = function () {
          const delta = advancementDelta();
          const values = {
            body: parseInt((state.attributes || {}).body ?? '0', 10) || 0,
            talent: parseInt((state.attributes || {}).talent ?? '0', 10) || 0,
            spirit: parseInt((state.attributes || {}).spirit ?? '0', 10) || 0,
            mind: parseInt((state.attributes || {}).mind ?? '0', 10) || 0,
          };
          ['body', 'talent', 'spirit', 'mind'].forEach(function (key) {
            values[key] += parseInt((delta.attributes || {})[key] || '0', 10) || 0;
          });
          ['primary', 'secondary', 'tertiary'].forEach(function (roleKey) {
            const targetKey = String((attributeRoleMap || {})[roleKey] || '').trim().toLowerCase();
            if (targetKey && Object.prototype.hasOwnProperty.call(values, targetKey)) {
              values[targetKey] += parseInt((delta.roleAttributes || {})[roleKey] || '0', 10) || 0;
            }
          });
          let highestRemaining = parseInt(delta.highestAttribute || '0', 10) || 0;
          const order = ['body', 'talent', 'spirit', 'mind'];
          const resolveHighestKey = function () {
            return order.reduce(function (selected, key) {
              if (!selected) {
                return key;
              }
              return values[key] > values[selected] ? key : selected;
            }, '');
          };
          while (highestRemaining > 0) {
            const key = resolveHighestKey();
            if (!key) {
              break;
            }
            values[key] += 1;
            highestRemaining -= 1;
          }
          while (highestRemaining < 0) {
            const key = resolveHighestKey();
            if (!key) {
              break;
            }
            values[key] -= 1;
            highestRemaining += 1;
          }
          return values;
        };
        const techniqueCatalogMap = new Map();
        techniqueCatalog.forEach(function (entry) {
          const key = String(entry && entry.name || '').trim().toLowerCase();
          if (key) {
            techniqueCatalogMap.set(key, entry);
          }
        });
        const normalizeTechniqueKey = function (value) {
          return String(value == null ? '' : value)
            .trim()
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, '_')
            .replace(/^_+|_+$/g, '');
        };
        const resolveTechniqueCatalogEntry = function (name) {
          return techniqueCatalogMap.get(String(name || '').trim().toLowerCase()) || null;
        };
        const resolveTechniqueKeyFromName = function (name) {
          const reference = resolveTechniqueCatalogEntry(name);
          if (reference) {
            return normalizeTechniqueKey(reference.name || name || '');
          }
          return normalizeTechniqueKey(name || '');
        };
        const activeTechniqueRows = function () {
          return (Array.isArray(state.techniques) ? state.techniques : []).map(function (entry) {
            const name = String(entry && entry.name || '').trim();
            const level = normalizeTechniqueLevel(entry && entry.level || 0);
            if (!name || level <= 0) {
              return null;
            }
            const reference = resolveTechniqueCatalogEntry(name) || {};
            return {
              name: name,
              key: resolveTechniqueKeyFromName(name),
              level: level,
              archetype: String(reference.archetype || entry && entry.archetype || '').trim(),
              tagline: String(reference.tagline || entry && entry.tagline || '').trim(),
            };
          }).filter(Boolean);
        };
        const ownedTechniqueLevelByKey = function (targetKey) {
          const normalizedTarget = normalizeTechniqueKey(targetKey || '');
          if (!normalizedTarget) {
            return 0;
          }
          return activeTechniqueRows().reduce(function (best, entry) {
            return entry.key === normalizedTarget ? Math.max(best, entry.level) : best;
          }, 0);
        };
        const activeTechniqueNamesMatching = function (predicate) {
          return activeTechniqueRows().filter(function (entry) {
            return typeof predicate === 'function' ? !!predicate(entry) : true;
          }).map(function (entry) {
            return entry.name;
          });
        };
        const grantedTechniqueRows = function () {
          const rows = [];
          const pushGranted = function (name, sourceLabel, levelValue) {
            const techniqueName = String(name || '').trim();
            const source = String(sourceLabel || '').trim();
            if (!techniqueName || !source) {
              return;
            }
            const reference = resolveTechniqueCatalogEntry(techniqueName) || {};
            rows.push({
              name: techniqueName,
              key: resolveTechniqueKeyFromName(techniqueName),
              level: Math.max(1, Math.min(3, parseInt(levelValue || '1', 10) || 1)),
              archetype: String(reference.archetype || '').trim(),
              tagline: String(reference.tagline || '').trim(),
              grantedBy: source,
              isGranted: true,
            });
          };
          [1, 2, 3].forEach(function (index) {
            const techniqueName = normalizeSingleLineText((state.selectedOptions || {})['blade_smith_arsenal_' + String(index)] || '');
            if (techniqueName) {
              pushGranted(techniqueName, 'Blade Smith', index);
            }
          });
          const weaponsmithPrimary = normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_primary || '');
          if (weaponsmithPrimary) {
            const owned = activeTechniqueRows().find(function (entry) { return entry.name === weaponsmithPrimary; });
            pushGranted(weaponsmithPrimary, 'Weaponsmith', owned ? owned.level : 1);
          }
          const weaponsmithSecondary = normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_secondary || '');
          if (weaponsmithSecondary) {
            pushGranted(weaponsmithSecondary, 'Weaponsmith', 1);
          }
          const warringLevelThree = normalizeSingleLineText((state.selectedOptions || {}).warring_weapon_technique || '');
          if (warringLevelThree) {
            pushGranted(warringLevelThree, 'Warring Ascendant', 3);
          }
          const warringLevelTwo = normalizeSingleLineText((state.selectedOptions || {}).warring_bonus_technique || '');
          if (warringLevelTwo) {
            pushGranted(warringLevelTwo, 'Warring Ascendant', 2);
          }
          return rows.sort(function (left, right) {
            return String(left && left.name || '').localeCompare(String(right && right.name || ''), undefined, { sensitivity: 'base' });
          });
        };
        const isWeaponTechniqueCatalogEntry = function (entry) {
          if (!entry || typeof entry !== 'object') {
            return false;
          }
          if (entry.is_weapon === true) {
            return true;
          }
          const key = normalizeTechniqueKey(entry.key || entry.name || '');
          if (key === 'blade_smith' || key === 'weaponsmith') {
            return false;
          }
          const searchable = [
            String(entry.name || '').trim(),
            String(entry.tagline || '').trim(),
            String(entry.keywords || '').trim(),
          ].join(' ').toLowerCase();
          return searchable.indexOf('weapon') >= 0;
        };
        const isWeaponTechniqueName = function (name) {
          return isWeaponTechniqueCatalogEntry(resolveTechniqueCatalogEntry(name) || {});
        };
        const resourceEntriesForTechnique = function (techniqueKey) {
          const entries = resourceCatalog[normalizeTechniqueKey(techniqueKey)] || [];
          return Array.isArray(entries) ? entries.slice() : [];
        };
        const variantEntriesFor = function (techniqueKey, actionKey) {
          const key = normalizeTechniqueKey(techniqueKey) + ':' + String(actionKey || '').trim().toLowerCase();
          const entries = variantCatalog[key] || [];
          return Array.isArray(entries) ? entries.slice() : [];
        };
        const stanceEntriesForTechnique = function (techniqueKey) {
          const entries = stanceCatalog[normalizeTechniqueKey(techniqueKey)] || [];
          return Array.isArray(entries) ? entries.slice() : [];
        };
        const normalizeOutlookKey = function (value) {
          return String(value == null ? '' : value)
            .trim()
            .toLowerCase()
            .replace(/^the\s+/, '')
            .trim();
        };
        const resolveBoonCatalogEntries = function (outlook) {
          const directKey = String(outlook == null ? '' : outlook).trim();
          if (!directKey) {
            return [];
          }
          if (Array.isArray(boonCatalog[directKey])) {
            return boonCatalog[directKey];
          }
          const normalizedTarget = normalizeOutlookKey(directKey);
          const fallbackKey = Object.keys(boonCatalog).find(function (label) {
            return normalizeOutlookKey(label) === normalizedTarget;
          });
          return fallbackKey && Array.isArray(boonCatalog[fallbackKey]) ? boonCatalog[fallbackKey] : [];
        };
        const currentBoonRankBonuses = function () {
          let total = 0;
          let ability = 0;
          const lookup = activeBoonLookup();
          (state.boons || []).forEach(function (name) {
            const entry = lookup.get(String(name || '').trim()) || {};
            total += Math.max(0, parseInt(entry.rank_bonus_total || '0', 10) || 0);
            ability += Math.max(0, parseInt(entry.rank_bonus_ability || '0', 10) || 0);
          });
          return {
            total: total,
            ability: ability,
          };
        };
        const currentBoonRankBreakdown = function () {
          const lookup = activeBoonLookup();
          return (state.boons || []).map(function (name) {
            const label = String(name || '').trim();
            const entry = lookup.get(label) || {};
            const total = Math.max(0, parseInt(entry.rank_bonus_total || '0', 10) || 0);
            const ability = Math.max(0, parseInt(entry.rank_bonus_ability || '0', 10) || 0);
            return {
              label: label,
              total: total,
              ability: ability,
            };
          }).filter(function (entry) {
            return entry.label && (entry.total > 0 || entry.ability > 0);
          });
        };
        const currentCharacterRankBreakdownHtml = function () {
          const rows = [];
          const startingRanks = Math.max(0, parseInt(state.ranks.total || '0', 10) || 0);
          rows.push('<div class="rank-breakdown-row"><strong>' + escapeHtml(String(startingRanks)) + ' Ranks</strong><span>Starting</span></div>');
          const advancementRanks = Math.max(0, advancementDelta().characterRanks);
          if (advancementRanks > 0) {
            rows.push('<div class="rank-breakdown-row"><strong>+' + escapeHtml(String(advancementRanks)) + ' Ranks</strong><span>Advancements</span></div>');
          }
          currentBoonRankBreakdown().forEach(function (entry) {
            if (entry.total > 0) {
              rows.push('<div class="rank-breakdown-row"><strong>+' + escapeHtml(String(entry.total)) + ' Ranks</strong><span>' + escapeHtml(entry.label) + (entry.ability > 0 ? ' (Ability)' : '') + '</span></div>');
            } else if (entry.ability > 0) {
              rows.push('<div class="rank-breakdown-row"><strong>+' + escapeHtml(String(entry.ability)) + ' Ranks</strong><span>' + escapeHtml(entry.label) + ' (Ability)</span></div>');
            }
          });
          return rows.join('');
        };
        const saveState = function (options) {
          const config = options && typeof options === 'object' ? options : {};
          try {
            window.localStorage.setItem(storageKey, JSON.stringify(state));
          } catch (error) {}
          scheduleDossierStatePersist(characterName, 'character_editor', cloneValue(state), {
            manage: manageMode,
            delay: config.immediate ? 0 : 220,
            immediate: !!config.immediate
          });
        };
        shell.__getCharacterEditorState = function () {
          return cloneValue(state);
        };
        const skillNameByKey = new Map();
        skillMeta.forEach(function (entry) {
          const key = String(entry && entry.key || '').trim();
          if (key) {
            skillNameByKey.set(key, String(entry && entry.name || key).trim());
          }
        });
        const structuredLabelByKey = new Map();
        structuredMeta.forEach(function (entry) {
          const key = String(entry && entry.key || '').trim();
          if (key) {
            structuredLabelByKey.set(key, String(entry && entry.label || key).trim());
          }
        });
        shell.__applyAdvancementEffects = function (payload) {
          advancementEffects = {
            current: normalizeAdvancementEffects(payload && payload.current),
            initial: normalizeAdvancementEffects(payload && payload.initial),
          };
          applyAttributeFields();
          applyRanks();
          applyOutlooksAndBoons();
          applyTechniques();
        };
        const readEditableNodeValue = function (node) {
          if (!node) {
            return '';
          }
          return 'value' in node
            ? String(node.value == null ? '' : node.value)
            : String(node.innerText || node.textContent || '');
        };
        const writeEditableNodeValue = function (node, value) {
          if (!node) {
            return;
          }
          const nextValue = String(value == null ? '' : value);
          if ('value' in node) {
            node.value = nextValue;
          } else {
            node.textContent = nextValue;
          }
        };
        const collapseEditableSelectionToEnd = function (node) {
          if (node && 'setSelectionRange' in node) {
            try {
              const length = String(node.value || '').length;
              node.setSelectionRange(length, length);
            } catch (error) {}
            return;
          }
          try {
            const selection = window.getSelection();
            if (!selection) {
              return;
            }
            const range = document.createRange();
            range.selectNodeContents(node);
            range.collapse(false);
            selection.removeAllRanges();
            selection.addRange(range);
          } catch (error) {}
        };
        const sanitizeSingleLineEditableNode = function (node) {
          const nextText = normalizeSingleLineText(readEditableNodeValue(node));
          if ('value' in node) {
            if (String(node.value || '') !== nextText) {
              node.value = nextText;
            }
            return nextText;
          }
          if (String(node.textContent || '') !== nextText || (node.childNodes && node.childNodes.length > 1)) {
            node.textContent = nextText;
            collapseEditableSelectionToEnd(node);
          }
          return nextText;
        };
        const insertSingleLineText = function (node, value) {
          const nextText = normalizeSingleLineText(value);
          if (node && 'setRangeText' in node) {
            try {
              const start = typeof node.selectionStart === 'number' ? node.selectionStart : String(node.value || '').length;
              const end = typeof node.selectionEnd === 'number' ? node.selectionEnd : start;
              node.setRangeText(nextText, start, end, 'end');
              return;
            } catch (error) {
              node.value = nextText;
              return;
            }
          }
          try {
            if (document.queryCommandSupported && document.queryCommandSupported('insertText')) {
              document.execCommand('insertText', false, nextText);
              return;
            }
          } catch (error) {}
          const selection = window.getSelection();
          if (!selection || !selection.rangeCount) {
            writeEditableNodeValue(node, nextText);
            return;
          }
          const range = selection.getRangeAt(0);
          range.deleteContents();
          const textNode = document.createTextNode(nextText);
          range.insertNode(textNode);
          range.setStartAfter(textNode);
          range.collapse(true);
          selection.removeAllRanges();
          selection.addRange(range);
        };
        const normalizeSkillRank = function (value) {
          return Math.max(0, Math.min(3, parseInt(value || '0', 10) || 0));
        };
        const normalizeAbilityWordRows = function (rows) {
          if (!Array.isArray(rows)) {
            return [];
          }
          return rows.map(function (entry) {
            return {
              term: normalizeSingleLineText(entry && entry.term || ''),
              cost: Math.max(0, parseInt(entry && entry.cost || '0', 10) || 0),
            };
          }).filter(function (entry) {
            return entry.term || entry.cost > 0;
          });
        };
        state.ability.keywords = normalizeAbilityWordRows((state.ability || {}).keywords || []);
        const normalizeStructuredDynamicState = function (value) {
          return value && typeof value === 'object' ? cloneValue(value) || {} : {};
        };
        const normalizeSelectedOptionsState = function (value) {
          return value && typeof value === 'object' ? cloneValue(value) || {} : {};
        };
        state.structuredDynamic = normalizeStructuredDynamicState(state.structuredDynamic);
        state.selectedOptions = normalizeSelectedOptionsState(state.selectedOptions);
        const rankLabel = function (value) {
          const rank = normalizeSkillRank(value);
          if (rank <= 0) {
            return 'Rank 0';
          }
          return ['Rank I', 'Rank II', 'Rank III'][rank - 1] || 'Rank 0';
        };
        const renderStarHtml = function (rank) {
          let html = '';
          const count = normalizeSkillRank(rank);
          for (let index = 0; index < 3; index += 1) {
            html += index < count
              ? '<span class="skill-star-chip">✦</span>'
              : '<span class="skill-star-empty">✧</span>';
          }
          return html;
        };
        const totalSpentRanks = function () {
          const skillTotal = Object.values(state.ranks.skills || {}).reduce(function (sum, value) {
            return sum + normalizeSkillRank(value);
          }, 0);
          const abilityTotal = normalizeAbilityWordRows((state.ability || {}).keywords || []).reduce(function (sum, entry) {
            return sum + Math.max(0, parseInt(entry && entry.cost || '0', 10) || 0);
          }, 0);
          return abilityTotal + skillTotal;
        };
        const normalizeTechniqueLevel = function (value) {
          return Math.max(0, Math.min(3, parseInt(value || '0', 10) || 0));
        };
        const techniqueRankLabel = function (value) {
          const rank = normalizeTechniqueLevel(value);
          if (rank <= 0) {
            return 'Rank 0';
          }
          return ['Rank I', 'Rank II', 'Rank III'][rank - 1] || 'Rank 0';
        };
        const parseTechniqueResourcePayload = function (raw) {
          try {
            return raw ? JSON.parse(String(raw)) || {} : {};
          } catch (error) {
            return {};
          }
        };
        const parseTechniqueResourceConfiguredValue = function (raw, attributes) {
          const text = String(raw || '').trim();
          if (!text) {
            return null;
          }
          if (/^-?\d+$/.test(text)) {
            return parseInt(text, 10) || 0;
          }
          const attr = attributes || {};
          const body = Math.max(0, parseInt(attr.body || '0', 10) || 0);
          const talent = Math.max(0, parseInt(attr.talent || '0', 10) || 0);
          const spirit = Math.max(0, parseInt(attr.spirit || '0', 10) || 0);
          const mind = Math.max(0, parseInt(attr.mind || '0', 10) || 0);
          switch (text.toLowerCase()) {
            case 'body':
              return body;
            case 'talent':
              return talent;
            case 'spirit':
              return spirit;
            case 'mind':
              return mind;
            case 'half_body':
              return Math.ceil(body / 2);
            case 'half_talent':
              return Math.ceil(talent / 2);
            case 'half_spirit':
              return Math.ceil(spirit / 2);
            case 'half_mind':
              return Math.ceil(mind / 2);
            case '2_plus_half_body':
              return 2 + Math.ceil(body / 2);
            case '2_plus_half_talent':
              return 2 + Math.ceil(talent / 2);
            case '2_plus_half_spirit':
              return 2 + Math.ceil(spirit / 2);
            case '2_plus_half_mind':
              return 2 + Math.ceil(mind / 2);
            default:
              return null;
          }
        };
        const shouldDisplayTechniqueResourceMaximum = function (startingValue, maximumValue, payload) {
          const info = payload && typeof payload === 'object' ? payload : {};
          const trackerStyle = String(info.tracker_style || '').trim().toLowerCase();
          if (trackerStyle === 'pool') {
            return false;
          }
          if (info.always_show_max) {
            return maximumValue != null;
          }
          if (trackerStyle === 'clock') {
            return maximumValue != null;
          }
          if (maximumValue == null) {
            return false;
          }
          if (startingValue == null) {
            return true;
          }
          return Number(maximumValue) !== Number(startingValue);
        };
        const techniqueResourceProfile = function (name, level, attributes) {
          const normalizedLevel = normalizeTechniqueLevel(level || 0);
          const techniqueKey = resolveTechniqueKeyFromName(name);
          const resourceEntries = resourceEntriesForTechnique(techniqueKey).filter(function (entry) {
            const minimumLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
            return minimumLevel <= normalizedLevel;
          });
          if (resourceEntries.length) {
            const directEntry = resourceEntries.reduce(function (selected, entry) {
              const resourceType = String(entry && entry.resource_type || '').trim().toLowerCase();
              const replaces = String(entry && entry.replaces_resource_key || '').trim().toLowerCase();
              const scope = String(entry && entry.scope || '').trim().toLowerCase();
              const payload = entry && typeof entry.payload === 'object' ? entry.payload : {};
              const isRelevant = resourceType === 'alt_resource'
                || !!replaces
                || scope.indexOf('transform') >= 0
                || !!payload.transformation_only;
              if (!isRelevant) {
                return selected;
              }
              if (!selected) {
                return entry;
              }
              const selectedLevel = Math.max(1, parseInt(selected && selected.level || '1', 10) || 1);
              const entryLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
              return entryLevel >= selectedLevel ? entry : selected;
            }, null);
            if (directEntry) {
              const replaces = String(directEntry.replaces_resource_key || '').trim().toLowerCase();
              const scope = String(directEntry.scope || '').trim().toLowerCase();
              const payload = directEntry && typeof directEntry.payload === 'object' ? directEntry.payload : {};
              const startingValue = parseTechniqueResourceConfiguredValue(directEntry.starting_value_formula || directEntry.starting_value || '', attributes);
              const configuredMaximum = parseTechniqueResourceConfiguredValue(directEntry.maximum_value_formula || directEntry.maximum_value || '', attributes);
              return {
                techniqueName: String(name || '').trim(),
                resourceName: String(directEntry.display_name || '').trim(),
                startingValue: startingValue,
                maximumValue: shouldDisplayTechniqueResourceMaximum(startingValue, configuredMaximum, payload)
                  ? configuredMaximum
                  : null,
                replacesResourceKey: replaces,
                isAltResource: String(directEntry.resource_type || '').trim().toLowerCase() === 'alt_resource' || !!replaces,
                isTransformation: scope.indexOf('transform') >= 0 || !!payload.transformation_only || replaces === 'focus_health_overlay',
                scope: scope,
              };
            }
          }
          const reference = resolveTechniqueCatalogEntry(name) || null;
          if (!reference) {
            return null;
          }
          const replaces = String(reference.replaces_resource_key || '').trim().toLowerCase();
          const scope = String(reference.resource_scope || '').trim().toLowerCase();
          const payload = parseTechniqueResourcePayload(reference.resource_payload_json || '');
          const isAlt = !!String(reference.alt_resource || '').trim();
          if (!isAlt && !replaces && scope.indexOf('transform') < 0) {
            return null;
          }
          const startingValue = parseTechniqueResourceConfiguredValue(reference.resource_starting_value || '', attributes);
          const configuredMaximum = parseTechniqueResourceConfiguredValue(reference.resource_maximum_value || '', attributes);
          return {
            techniqueName: String(reference.name || name || '').trim(),
            resourceName: String(reference.resource_name || '').trim(),
            startingValue: startingValue,
            maximumValue: shouldDisplayTechniqueResourceMaximum(startingValue, configuredMaximum, payload)
              ? configuredMaximum
              : null,
            replacesResourceKey: replaces,
            isAltResource: isAlt || !!replaces,
            isTransformation: scope.indexOf('transform') >= 0 || !!payload.transformation_only || replaces === 'focus_health_overlay',
            scope: scope,
          };
        };
        const activeTechniqueResourceProfiles = function (techniques, attributes) {
          return (Array.isArray(techniques) ? techniques : []).map(function (entry) {
            const name = String(entry && entry.name || '').trim();
            const level = normalizeTechniqueLevel(entry && entry.level || 0);
            if (!name || level <= 0) {
              return null;
            }
            return techniqueResourceProfile(name, level, attributes);
          }).filter(Boolean);
        };
        const activeAltFocusProfiles = function (techniques, attributes) {
          return activeTechniqueResourceProfiles(techniques, attributes).filter(function (profile) {
            return !!profile && (profile.replacesResourceKey.indexOf('focus') >= 0);
          });
        };
        const techniqueDrivenFocusPresentation = function (techniques, attributes, structuredState) {
          const sourceAttributes = attributes && typeof attributes === 'object' ? attributes : (state.attributes || {});
          const sourceStructured = structuredState && typeof structuredState === 'object' ? structuredState : ((state.structured && state.structured.focus) || {});
          const spiritValue = Math.max(0, parseInt(sourceAttributes.spirit || '0', 10) || 0);
          const mindValue = Math.max(0, parseInt(sourceAttributes.mind || '0', 10) || 0);
          let spellcrafterBonus = 0;
          let autophageActive = false;
          (Array.isArray(techniques) ? techniques : []).forEach(function (entry) {
            const name = String(entry && entry.name || '').trim().toLowerCase();
            const level = Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0));
            if (!name || level <= 0) {
              return;
            }
            if (name === 'spellcrafter' && level >= 2) {
              spellcrafterBonus += mindValue;
            }
            if (name === 'autophage') {
              autophageActive = true;
            }
          });
          const baseFocusFloor = 1 + Math.ceil(spiritValue / 2);
          const baseStarting = Math.max(
            0,
            parseInt(
              String(
                sourceStructured.starting != null && String(sourceStructured.starting).trim() !== ''
                  ? sourceStructured.starting
                  : (sourceStructured.maximum != null && String(sourceStructured.maximum).trim() !== ''
                    ? sourceStructured.maximum
                    : 0)
              ),
              10
            ) || 0
          );
          const profiles = activeAltFocusProfiles(techniques, sourceAttributes);
          const profile = profiles.length === 1 ? profiles[0] : null;
          let startingValue = profile && profile.startingValue != null
            ? Math.max(0, parseInt(profile.startingValue || '0', 10) || 0)
            : baseStarting;
          let maximumValue = profile && profile.maximumValue != null
            ? Math.max(0, parseInt(profile.maximumValue || '0', 10) || 0)
            : null;
          if (spellcrafterBonus > 0) {
            startingValue += spellcrafterBonus;
          }
          if (!profile && autophageActive) {
            maximumValue = null;
            startingValue = baseFocusFloor;
          }
          return {
            label: profile && profile.resourceName ? profile.resourceName : 'Focus',
            starting: Math.max(0, startingValue),
            maximum: maximumValue,
            hidden: autophageActive,
            profile: profile,
            spellcrafterBonus: spellcrafterBonus,
          };
        };
        const techniqueCompatibilityError = function (techniques, attributes) {
          const altProfiles = activeAltFocusProfiles(techniques, attributes);
          if (altProfiles.length > 1) {
            return 'Only one technique that replaces Focus-like resources can be assigned at a time.';
          }
          const transformationProfiles = activeTechniqueResourceProfiles(techniques, attributes).filter(function (profile) {
            return !!profile && profile.isTransformation;
          });
          if (transformationProfiles.length > 1) {
            return 'Only one transformation technique can be assigned at a time.';
          }
          return '';
        };
        const applyChangelog = function () {
          const html = renderChangelogHtml(readCharacterChangelog(characterName), changelogManage);
          shell.querySelectorAll('[data-changelog-list]').forEach(function (node) {
            node.innerHTML = html;
          });
          if (changelogManage) {
            shell.querySelectorAll('[data-changelog-clear]').forEach(function (button) {
              button.onclick = function () {
                writeCharacterChangelog(characterName, []);
                scheduleDossierStatePersist(characterName, 'changelog', [], { manage: manageMode, delay: 120 });
                applyChangelog();
              };
            });
            shell.querySelectorAll('[data-changelog-delete]').forEach(function (button) {
              button.onclick = function () {
                const index = Math.max(0, parseInt(button.getAttribute('data-changelog-delete') || '0', 10) || 0);
                const entries = readCharacterChangelog(characterName);
                if (index >= entries.length) {
                  return;
                }
                entries.splice(index, 1);
                writeCharacterChangelog(characterName, entries);
                scheduleDossierStatePersist(characterName, 'changelog', entries, { manage: manageMode, delay: 120 });
                applyChangelog();
              };
            });
          }
        };
        shell.__applyChangelog = applyChangelog;
        const applyJournal = function () {
          const root = shell.querySelector('[data-journal-root]');
          if (!root) {
            return;
          }
          const journalState = normalizeJournalSections(state.journal || {});
          state.journal = journalState;
          const activeIndex = journalState.active;
          const activeSection = journalState.sections[activeIndex] || journalState.sections[0] || { title: 'Default', left: '', right: '' };
          const tabsHtml = journalState.sections.map(function (section, index) {
            return '<button class="journal-tab-button' + (index === activeIndex ? ' active' : '') + '" type="button" data-journal-tab="' + String(index) + '">' + escapeHtml(section.title || ('Section ' + String(index + 1))) + '</button>';
          }).join('');
          const addButtonHtml = sheetEditable
            ? '<button class="journal-tab-button add" type="button" data-journal-add>+ Add Section</button>'
            : '';
          const leftPane = sheetEditable
            ? '<textarea class="journal-page-input" data-journal-input="left" spellcheck="false">' + escapeHtml(activeSection.left || '') + '</textarea>'
            : '<div class="journal-page-display">' + escapeHtml(activeSection.left || '') + '</div>';
          const rightPane = sheetEditable
            ? '<textarea class="journal-page-input" data-journal-input="right" spellcheck="false">' + escapeHtml(activeSection.right || '') + '</textarea>'
            : '<div class="journal-page-display">' + escapeHtml(activeSection.right || '') + '</div>';
          root.innerHTML = '<div class="journal-workspace">'
            + '<div class="journal-sidebar">'
            + '<div class="journal-sidebar-header"><div class="journal-sidebar-title">Sections</div>' + addButtonHtml + '</div>'
            + tabsHtml
            + '</div>'
            + '<div class="journal-pane">'
            + '<div class="journal-pane-header"><div class="journal-pane-title">' + escapeHtml(activeSection.title || 'Default') + '</div></div>'
            + '<div class="journal-pages">'
            + '<div class="journal-page"><div class="journal-page-label">Page I</div>' + leftPane + '</div>'
            + '<div class="journal-page"><div class="journal-page-label">Page II</div>' + rightPane + '</div>'
            + '</div></div></div>';
          root.querySelectorAll('[data-journal-tab]').forEach(function (button) {
            button.addEventListener('click', function () {
              state.journal.active = Math.max(0, parseInt(button.getAttribute('data-journal-tab') || '0', 10) || 0);
              applyJournal();
            });
          });
          const addButton = root.querySelector('[data-journal-add]');
          if (addButton) {
            addButton.addEventListener('click', function () {
              const nextIndex = (state.journal.sections || []).length + 1;
              state.journal.sections.push({
                title: nextIndex === 1 ? 'Default' : ('Section ' + String(nextIndex)),
                left: '',
                right: '',
              });
              state.journal.active = state.journal.sections.length - 1;
              saveState({ immediate: true });
              applyJournal();
            });
          }
          root.querySelectorAll('[data-journal-input]').forEach(function (input) {
            const side = String(input.getAttribute('data-journal-input') || '').trim();
            input.addEventListener('input', function () {
              const section = state.journal.sections[state.journal.active];
              if (!section || (side !== 'left' && side !== 'right')) {
                return;
              }
              section[side] = normalizeMultilineText(input.value || '');
              saveState();
            });
          });
        };
        shell.__applyJournal = applyJournal;
        const applyPersonalFields = function () {
          Object.keys(state.personal || {}).forEach(function (key) {
            shell.querySelectorAll('[data-inline-field-value="' + key + '"]').forEach(function (node) {
              writeEditableNodeValue(node, state.personal[key] || 'Unlisted');
              node.classList.remove('is-editing');
            });
          });
          const nameDisplay = document.querySelector('[data-character-display-name]');
          if (nameDisplay) {
            nameDisplay.textContent = state.personal.name || characterName;
          }
          const portraitSrc = normalizeTextValue(state.image) || 'https://placehold.co/800x960/png?text=Agent';
          shell.querySelectorAll('[data-character-image-display]').forEach(function (node) {
            if (node.getAttribute('src') !== portraitSrc) {
              node.setAttribute('src', portraitSrc);
            }
          });
        };
        const applyAttributeFields = function () {
          const derivedValues = derivedAttributeValues();
          const coreKeys = ['body', 'talent', 'spirit', 'mind'];
          coreKeys.forEach(function (key) {
            const value = String(derivedValues[key] ?? '').trim();
            shell.querySelectorAll('[data-attribute-display="' + key + '"]').forEach(function (node) {
              node.textContent = value || '0';
            });
          });
        };
        const applyAbilityFields = function () {
          const summaryText = normalizeMultilineText((state.ability || {}).summary || '') || 'No ability summary was readable from the current sheet.';
          const detailsText = normalizeMultilineText((state.ability || {}).details || '') || 'No additional ability notes were listed.';
          const keywordRows = normalizeAbilityWordRows((state.ability || {}).keywords || []);
          shell.querySelectorAll('[data-ability-text-display="summary"]').forEach(function (node) {
            node.textContent = summaryText;
            node.classList.remove('is-editing');
          });
          shell.querySelectorAll('[data-ability-text-display="details"]').forEach(function (node) {
            node.textContent = detailsText;
          });
          shell.querySelectorAll('[data-ability-keyword-list]').forEach(function (node) {
            node.innerHTML = keywordRows.map(function (entry) {
              return '<div class="ability-keyword-row">'
                + '<span class="ability-keyword-term">' + escapeHtml(entry.term) + '</span>'
                + '<span class="ability-cost-pill">' + escapeHtml(String(entry.cost || 0)) + '</span>'
                + '</div>';
            }).join('');
          });
        };
        shell.__saveAbilityDetailsText = function (text) {
          if (!state.ability) {
            state.ability = {};
          }
          state.ability.details = normalizeMultilineText(text || '') || 'No additional ability notes were listed.';
          saveState({ immediate: true });
          applyAbilityFields();
        };
        const applyRanks = function () {
          shell.querySelectorAll('[data-skill-editor-key]').forEach(function (row) {
            const key = row.getAttribute('data-skill-editor-key') || '';
            const rank = normalizeSkillRank((state.ranks.skills || {})[key] || 0);
            const rankPill = row.querySelector('[data-skill-rank-pill]');
            const stars = row.querySelector('[data-skill-stars]');
            if (rankPill) {
              rankPill.textContent = '+' + String(rank);
            }
            if (stars) {
              stars.innerHTML = renderStarHtml(rank);
            }
          });
          const abilityPill = shell.querySelector('[data-ability-rank-pill]');
          const abilityStars = shell.querySelector('[data-ability-stars]');
          if (abilityPill) {
            abilityPill.textContent = 'Rank ' + String(normalizeSkillRank(state.ranks.ability));
          }
          if (abilityStars) {
            abilityStars.innerHTML = renderStarHtml(state.ranks.ability);
          }
          const usedNode = shell.querySelector('[data-character-ranks-used]');
          const totalNode = shell.querySelector('[data-character-ranks-total]');
          const totalTooltip = shell.querySelector('[data-character-ranks-total-tooltip]');
          if (usedNode) {
            usedNode.textContent = String(totalSpentRanks());
          }
          if (totalNode) {
            totalNode.textContent = String(currentRankTotalCap());
          }
          if (totalTooltip) {
            totalTooltip.innerHTML = currentCharacterRankBreakdownHtml();
          }
        };
        const applyStructuredEditorState = function () {
          shell.querySelectorAll('[data-structured-shell]').forEach(function (structuredShell) {
            structuredMeta.forEach(function (meta) {
              const key = String(meta.key || '').trim();
              if (!key) {
                return;
              }
              const merged = Object.assign({}, meta, state.structured[key] || {});
              if (key === 'health') {
                if (!String(merged.maximum || '').trim()) {
                  merged.maximum = String(merged.current || '').trim() || '0';
                }
                if (!String(merged.current || '').trim()) {
                  merged.current = String(merged.maximum || '').trim() || '0';
                }
              }
              if (key === 'focus') {
                if (!String(merged.starting || '').trim() && String(merged.maximum || '').trim()) {
                  merged.starting = String(merged.maximum || '').trim();
                }
                merged.maximum = '';
                if (!String(merged.current || '').trim()) {
                  merged.current = String(merged.starting || '').trim() || '0';
                }
              }
              if ((key === 'armor' || key === 'speed' || key === 'evasion' || key === 'action points') && !String(merged.starting || '').trim()) {
                merged.starting = String(merged.current || '').trim() || '0';
              }
              if (!String(merged.modifier || '').trim()) {
                merged.modifier = '0';
              }
              state.structured[key] = merged;
              const statNode = structuredShell.querySelector('[data-structured-stat="' + key + '"]');
              if (!statNode) {
                return;
              }
              statNode.setAttribute('data-current', String(merged.current || '').trim() || '0');
              if (String(merged.maximum || '').trim()) {
                statNode.setAttribute('data-max', String(merged.maximum || '').trim());
              } else {
                statNode.removeAttribute('data-max');
              }
              if (String(merged.starting || '').trim()) {
                statNode.setAttribute('data-base', String(merged.starting || '').trim());
              } else {
                statNode.removeAttribute('data-base');
              }
              statNode.setAttribute('data-modifier', String(merged.modifier || '').trim() || '0');
              const startingDisplay = statNode.querySelector('[data-structured-starting-display]');
              if (startingDisplay) {
                startingDisplay.textContent = String(merged.starting || '').trim() || '0';
              }
              const maxDisplay = statNode.querySelector('[data-structured-max-display]');
              if (maxDisplay) {
                maxDisplay.textContent = String(merged.maximum || '').trim() || '0';
              }
              const modifierDisplay = statNode.querySelector('[data-structured-modifier-display]');
              if (modifierDisplay) {
                const modifierValue = parseInt(String(merged.modifier || '0').trim(), 10) || 0;
                writeEditableNodeValue(modifierDisplay, modifierValue >= 0 ? '+' + String(modifierValue) : String(modifierValue));
              }
              if (key === 'health') {
                const maxNode = statNode.querySelector('[data-health-max-display]');
                if (maxNode) {
                  maxNode.textContent = String(merged.maximum || '').trim() || '0';
                }
              }
            });
            if (typeof structuredShell.__refreshStructuredDisplays === 'function') {
              structuredShell.__refreshStructuredDisplays();
            }
          });
        };
        const refreshStructuredShells = function (options) {
          shell.querySelectorAll('[data-structured-shell]').forEach(function (structuredShell) {
            if (typeof structuredShell.__refreshStructuredDisplays === 'function') {
              structuredShell.__refreshStructuredDisplays(options || { immediate: true });
            }
          });
        };
        const syncTechniqueDrivenStructuredState = function (previousTechniques, nextTechniques) {
          const focusState = Object.assign({}, (state.structured && state.structured.focus) || {});
          const previousPresentation = techniqueDrivenFocusPresentation(previousTechniques, state.attributes || {}, focusState);
          const nextPresentation = techniqueDrivenFocusPresentation(nextTechniques, state.attributes || {}, focusState);
          const previousStarting = Math.max(0, parseInt(previousPresentation && previousPresentation.starting || '0', 10) || 0);
          const nextStarting = Math.max(0, parseInt(nextPresentation && nextPresentation.starting || '0', 10) || 0);
          const currentValue = Math.max(0, parseInt(String(focusState.current != null ? focusState.current : previousStarting), 10) || 0);
          const previousSignature = JSON.stringify({
            label: previousPresentation && previousPresentation.label || 'Focus',
            starting: previousStarting,
            maximum: previousPresentation && previousPresentation.maximum != null ? previousPresentation.maximum : null,
            hidden: !!(previousPresentation && previousPresentation.hidden),
          });
          const nextSignature = JSON.stringify({
            label: nextPresentation && nextPresentation.label || 'Focus',
            starting: nextStarting,
            maximum: nextPresentation && nextPresentation.maximum != null ? nextPresentation.maximum : null,
            hidden: !!(nextPresentation && nextPresentation.hidden),
          });
          if (previousSignature === nextSignature) {
            return;
          }
          focusState.starting = String(nextStarting);
          focusState.maximum = nextPresentation && nextPresentation.maximum != null ? String(nextPresentation.maximum) : '';
          if (currentValue === previousStarting || !String(focusState.current || '').trim()) {
            focusState.current = String(nextStarting);
          }
          state.structured.focus = focusState;
        };
        const renderTechniquePillHtml = function (level) {
          let html = '';
          const count = normalizeTechniqueLevel(level);
          for (let index = 0; index < 3; index += 1) {
            html += '<span class="' + (index < count ? 'filled' : 'empty') + '">' + (index < count ? '✦' : '✧') + '</span>';
          }
          return html;
        };
        const splitTechniqueLevelDisplay = function (detailText, fallbackName) {
          const raw = String(detailText || '').trim();
          const fallback = String(fallbackName || '').trim() || 'Technique Level';
          if (!raw) {
            return {
              name: fallback,
              copy: 'No technique details were readable from the linked sheet.',
            };
          }
          let lines = raw.split(/\r?\n/).map(function (line) {
            return String(line || '').trim();
          }).filter(Boolean);
          if (lines.length && /^(?:level\s*)?(?:[1-3]|i{1,3})[.)\-:]*$/i.test(lines[0])) {
            lines = lines.slice(1);
          }
          if (lines.length) {
            const numberedNameMatch = lines[0].match(/^(?:level\s*)?(?:[1-3]|i(1, 3))[.)\-:]*\s*([^:]+?)(?:\s*:\s*(.*))?$/i);
            if (numberedNameMatch) {
              const levelName = String(numberedNameMatch[1] || '').trim() || fallback;
              const inlineCopy = String(numberedNameMatch[2] || '').trim();
              const remainder = lines.slice(1);
              const combinedCopy = ([inlineCopy].concat(remainder)).filter(Boolean).join('\n').trim();
              return {
                name: levelName,
                copy: combinedCopy || 'No technique details were readable from the linked sheet.',
              };
            }
          }
          if (!lines.length) {
            return {
              name: fallback,
              copy: raw,
            };
          }
          if (lines.length >= 2 && lines[0].length <= 72) {
            return {
              name: lines[0],
              copy: lines.slice(1).join('\n').trim() || fallback,
            };
          }
          return {
            name: fallback,
            copy: lines.join('\n').trim() || raw,
          };
        };
        const applyTechniques = function () {
          const listNode = shell.querySelector('[data-technique-list]');
          const usedNode = shell.querySelector('[data-technique-level-used]');
          const totalNode = shell.querySelector('[data-technique-level-total]');
          const dualWielderTechniqueFeatureDescriptions = {
            'Astral': 'Gain Tier/2 Focus.',
            'Blazing': 'Deal Tier/2 damage to your target.',
            'Umbral': 'Teleport to a space within Tier spaces.',
            'Vorpal': 'Restore Tier/2 Health.',
            'Phasing': 'This attack ignores its target\'s Armor.',
            'Whirling': 'Move your target Tier spaces.',
          };
          const techniqueOptionPillsHtml = function (entry) {
            const techniqueKey = resolveTechniqueKeyFromName(entry && entry.name || '');
            const ownedLevel = normalizeTechniqueLevel(entry && entry.level || 0);
            const pills = [];
            const pushPill = function (label, value, helperText) {
              const cleanValue = normalizeSingleLineText(value || '');
              if (!cleanValue) {
                return;
              }
              const helper = normalizeMultilineText(helperText || '');
              const helperMarkup = helper
                ? '<span class="mini-tag tooltip-anchor">?<span class="tooltip-popout">' + escapeHtml(helper) + '</span></span>'
                : '';
              pills.push('<span class="tech-option-pill"><span class="tech-option-pill-label">' + escapeHtml(String(label || '').trim()) + '</span><span class="tech-option-pill-value">' + escapeHtml(cleanValue) + '</span>' + helperMarkup + '</span>');
            };
            if (techniqueKey === 'blade_smith') {
              [1, 2, 3].slice(0, ownedLevel).forEach(function (index) {
                pushPill('Arsenal ' + String(index), (state.selectedOptions || {})['blade_smith_arsenal_' + String(index)] || '', '');
              });
            } else if (techniqueKey === 'weaponsmith') {
              pushPill('Primary Form', (state.selectedOptions || {}).weaponsmith_primary || '', '');
              pushPill('Secondary Form', (state.selectedOptions || {}).weaponsmith_secondary || '', '');
            } else if (techniqueKey === 'dual_wielder' && ownedLevel >= 3) {
              const selectedEffects = [1, 2].map(function (index) {
                return normalizeSingleLineText((state.selectedOptions || {})['dual_wielder_feature_' + String(index)] || '');
              }).filter(Boolean);
              const helperLines = selectedEffects.map(function (effect) {
                return effect + ': ' + (dualWielderTechniqueFeatureDescriptions[effect] || '');
              }).filter(Boolean);
              pushPill('Selected Options', selectedEffects.join(' & '), helperLines.join('\n'));
            } else if (techniqueKey === 'warring_ascendant') {
              pushPill('Lvl 3 Technique', (state.selectedOptions || {}).warring_weapon_technique || '', '');
              if (ownedLevel >= 2) {
                pushPill('Lvl 2 Technique', (state.selectedOptions || {}).warring_bonus_technique || '', '');
              }
            } else if (techniqueKey === 'spellcrafter') {
              [1, 2, 3].slice(0, ownedLevel).forEach(function (index) {
                pushPill('Augment ' + String(index), (state.selectedOptions || {})['spellcrafter_augment_' + String(index)] || '', '');
              });
            }
            return pills.length ? '<div class="tech-option-pill-row">' + pills.join('') + '</div>' : '';
          };
          const activeRows = (state.techniques || [])
            .map(function (entry) {
              return {
                name: String(entry && entry.name || '').trim(),
                level: normalizeTechniqueLevel(entry && entry.level || 0),
              };
            })
            .filter(function (entry) {
              return entry.name && entry.level > 0;
            });
          if (usedNode) {
            usedNode.textContent = String(activeRows.reduce(function (sum, entry) { return sum + entry.level; }, 0));
          }
          if (totalNode) {
            totalNode.textContent = String(currentTechniqueLevelCap());
          }
          if (!listNode) {
            renderStructuredDynamicSections();
            renderSelectedOptionsSections();
            refreshStructuredShells();
            return;
          }
          const sortedActiveRows = activeRows.slice().sort(function (left, right) {
            return String(left && left.name || '').localeCompare(String(right && right.name || ''), undefined, { sensitivity: 'base' });
          });
          const displayRows = sortedActiveRows.concat(grantedTechniqueRows());
          if (!displayRows.length) {
            listNode.innerHTML = '<div class="manual-prose">No readable techniques were found on the linked sheet yet.</div>';
            renderStructuredDynamicSections();
            renderSelectedOptionsSections();
            refreshStructuredShells();
            return;
          }
          listNode.innerHTML = displayRows.map(function (entry) {
            const reference = resolveTechniqueCatalogEntry(entry.name) || {};
            const archetype = String(reference.archetype || '').trim() || 'Technique';
            const tagline = String(reference.tagline || '').trim();
            const details = Array.isArray(reference.details_by_level) ? reference.details_by_level : [];
            const levelNames = Array.isArray(reference.level_names) ? reference.level_names : [];
            const grantedBy = String(entry && entry.grantedBy || '').trim();
            const grantedMarker = grantedBy
              ? '<span class="tech-granted-indicator tooltip-anchor">&#9203;<span class="tooltip-popout">Granted by ' + escapeHtml(grantedBy) + ' Technique</span></span>'
              : '';
            const techniqueLevelBlockHtml = function (levelIndex, fallbackCopy) {
              if (normalizeTechniqueLevel(entry.level) < levelIndex) {
                return '';
              }
              const display = splitTechniqueLevelDisplay(
                details[levelIndex - 1] || fallbackCopy,
                levelNames[levelIndex - 1] || ('Level ' + ['I', 'II', 'III'][levelIndex - 1])
              );
              return '<div class="tech-level-block level-' + String(levelIndex - 1) + '"><div class="tech-level-title">Level ' + ['I', 'II', 'III'][levelIndex - 1] + '</div><div class="tech-level-name">' + escapeHtml(display.name) + '</div><div class="tech-level-copy">' + escapeHtml(display.copy) + '</div></div>';
            };
            return '<details class="tech-accordion' + (grantedBy ? ' is-granted' : '') + '">'
              + '<summary class="expand-glow">'
              + '<div class="tech-name-row">'
              + '<div class="tech-name-main"><div class="tech-name">' + escapeHtml(entry.name) + '</div>' + grantedMarker + '</div>'
              + '<span class="tech-level-pill">' + renderTechniquePillHtml(entry.level) + '</span>'
              + '</div>'
              + techniqueOptionPillsHtml(entry)
              + '<div class="tech-meta-line">'
              + '<span class="tech-archetype-pill">' + escapeHtml(archetype) + '</span>'
              + (tagline ? '<span class="tech-keywords">// ' + escapeHtml(tagline) + '</span>' : '')
              + '</div>'
              + '</summary>'
              + techniqueLevelBlockHtml(1, 'No technique details were readable from the linked sheet.')
              + techniqueLevelBlockHtml(2, 'No Level II detail was listed.')
              + techniqueLevelBlockHtml(3, 'No Level III detail was listed.')
              + '</details>';
          }).join('');
          renderStructuredDynamicSections();
          renderSelectedOptionsSections();
          refreshStructuredShells();
        };
        const structuredDynamicEditable = String(shell.getAttribute('data-character-editable') || '').trim().toLowerCase() === 'true';
        const ensureStructuredDynamicBucket = function (key) {
          if (!state.structuredDynamic || typeof state.structuredDynamic !== 'object') {
            state.structuredDynamic = {};
          }
          if (!state.structuredDynamic[key] || typeof state.structuredDynamic[key] !== 'object') {
            state.structuredDynamic[key] = {};
          }
          return state.structuredDynamic[key];
        };
        const structuredStatIconHtml = function (key) {
          switch (normalizeTechniqueKey(key)) {
            case 'clock':
              return '&#9716;';
            case 'health':
              return '&#9829;';
            case 'focus':
              return '&#9678;';
            case 'armor':
              return '&#9670;';
            case 'evasion':
              return '&#8635;';
            case 'speed':
              return '&#8594;';
            case 'action_points':
              return '&#10022;';
            default:
              return '';
          }
        };
        const currentClockResourceRows = function () {
          const rows = [];
          const seen = new Set();
          activeTechniqueRows().forEach(function (entry) {
            resourceEntriesForTechnique(entry.key).forEach(function (resource) {
              const payload = resource && typeof resource.payload === 'object' ? resource.payload : {};
              if (String(resource && resource.resource_type || '').trim().toLowerCase() !== 'tracker') {
                return;
              }
              if (String(payload.tracker_style || '').trim().toLowerCase() !== 'clock') {
                return;
              }
              const minimumLevel = Math.max(1, parseInt(resource && resource.level || '1', 10) || 1);
              if (entry.level < minimumLevel) {
                return;
              }
              const resourceKey = normalizeTechniqueKey(resource && resource.resource_key || '');
              if (!resourceKey || seen.has(resourceKey)) {
                return;
              }
              seen.add(resourceKey);
              rows.push({
                technique: entry.name,
                techniqueKey: entry.key,
                resourceKey: resourceKey,
                displayName: String(resource && resource.display_name || resourceKey).trim(),
                startingValue: Math.max(0, parseInt(resource && resource.starting_value || '0', 10) || 0),
                maximumValue: Math.max(1, parseInt((resource && resource.maximum_value) != null ? resource.maximum_value : (resource && resource.starting_value) || '0', 10) || 1),
              });
            });
          });
          return rows;
        };
        const clockSegmentWidths = function (currentValue, maxValue) {
          const total = Math.max(1, parseInt(maxValue || '1', 10) || 1);
          const current = Math.max(0, Math.min(total, parseInt(currentValue || '0', 10) || 0));
          const widths = [];
          const wholeSegments = Math.floor(current);
          const partial = Math.max(0, Math.min(1, current - wholeSegments));
          for (let index = 0; index < total; index += 1) {
            if (index < wholeSegments) {
              widths.push(1);
              continue;
            }
            if (index === wholeSegments && partial > 0) {
              widths.push(partial);
              continue;
            }
            widths.push(0);
          }
          return widths;
        };
        const polarToCartesian = function (centerX, centerY, radius, angleDegrees) {
          const radians = (angleDegrees - 90) * Math.PI / 180;
          return {
            x: centerX + (radius * Math.cos(radians)),
            y: centerY + (radius * Math.sin(radians)),
          };
        };
        const svgWedgePath = function (centerX, centerY, innerRadius, outerRadius, startAngle, endAngle) {
          const outerStart = polarToCartesian(centerX, centerY, outerRadius, endAngle);
          const outerEnd = polarToCartesian(centerX, centerY, outerRadius, startAngle);
          const innerStart = polarToCartesian(centerX, centerY, innerRadius, startAngle);
          const innerEnd = polarToCartesian(centerX, centerY, innerRadius, endAngle);
          const largeArc = (endAngle - startAngle) <= 180 ? '0' : '1';
          return [
            'M', outerStart.x.toFixed(3), outerStart.y.toFixed(3),
            'A', outerRadius.toFixed(3), outerRadius.toFixed(3), '0', largeArc, '0', outerEnd.x.toFixed(3), outerEnd.y.toFixed(3),
            'L', innerStart.x.toFixed(3), innerStart.y.toFixed(3),
            'A', innerRadius.toFixed(3), innerRadius.toFixed(3), '0', largeArc, '1', innerEnd.x.toFixed(3), innerEnd.y.toFixed(3),
            'Z'
          ].join(' ');
        };
        const renderClockDemoSvg = function (currentValue, editable) {
          const total = 8;
          const normalized = Math.max(0, Math.min(total, parseInt(currentValue || '0', 10) || 0));
          const segments = [];
          for (let index = 0; index < total; index += 1) {
            const startAngle = index * (360 / total);
            const endAngle = (index + 1) * (360 / total);
            segments.push(
              '<path class="structured-clock-demo-segment'
                + (index < normalized ? ' is-active' : '')
                + (editable ? ' is-clickable' : '')
                + '" d="' + svgWedgePath(50, 50, 19, 39, startAngle, endAngle) + '"'
                + (editable ? ' data-clock-demo-segment="' + String(index) + '" tabindex="0" role="button" aria-label="Set clock to ' + String(index + 1) + ' filled segments"' : '')
                + '></path>'
            );
          }
          return '<svg class="structured-clock-demo-svg" viewBox="0 0 100 100" aria-hidden="true">' + segments.join('') + '</svg>';
        };
        const currentStanceOptions = function () {
          const seen = new Set();
          const rows = [];
          activeTechniqueRows().forEach(function (entry) {
            if (String(entry && entry.key || '').trim() === 'master_at_arms') {
              return;
            }
            stanceEntriesForTechnique(entry.key).forEach(function (stance) {
              const stanceKey = String(stance && stance.key || '').trim();
              const stanceLabel = String(stance && stance.label || stanceKey).trim();
              const normalizedStanceText = (stanceKey + ' ' + stanceLabel).toLowerCase();
              if (normalizedStanceText.indexOf('armament') >= 0 || normalizedStanceText.indexOf('master-at-arms') >= 0 || normalizedStanceText.indexOf('master at arms') >= 0) {
                return;
              }
              if (!stanceKey || seen.has(stanceKey)) {
                return;
              }
              seen.add(stanceKey);
              let resolvedLabel = stanceLabel;
              if (String(entry && entry.key || '').trim() === 'aerial_master') {
                resolvedLabel = 'Flight Stance';
              }
              rows.push({
                key: stanceKey,
                label: resolvedLabel,
              });
            });
          });
          return rows;
        };
        const updateSelectedOptionsShellState = function () {
          shell.querySelectorAll('[data-selected-options-shell]:not([data-selected-options-shell-old])').forEach(function (details) {
            const hint = details.querySelector('[data-selected-options-hint]');
            const summary = details.querySelector('[data-selected-options-summary]');
            if (hint) {
              hint.textContent = details.open ? 'Click To Collapse' : 'Click To Expand';
            }
            if (summary) {
              summary.hidden = true;
              summary.textContent = '';
            }
          });
        };
        const renderStructuredDynamicSections = function () {
          const roots = Array.from(shell.querySelectorAll('[data-structured-dynamic-root]'));
          const clockRoots = Array.from(shell.querySelectorAll('[data-structured-clock-stack]'));
          if (!roots.length && !clockRoots.length) {
            return;
          }
          const weaponTechniqueNames = activeTechniqueNamesMatching(function (entry) {
            return entry.key !== 'blade_smith' && String(entry.tagline || '').toLowerCase().indexOf('weapon') >= 0;
          });
          const fallbackTechniqueNames = activeTechniqueNamesMatching(function (entry) {
            return entry.key !== 'blade_smith';
          });
          const arsenalTechniqueNames = weaponTechniqueNames.length ? weaponTechniqueNames : fallbackTechniqueNames;
          const dynamicCards = [];
          const clockRowsHtml = [];
          const demoBucket = ensureStructuredDynamicBucket('demo');
          const demoClockValue = Math.max(0, Math.min(8, parseInt(demoBucket.clock_segments || '0', 10) || 0));
          demoBucket.clock_segments = demoClockValue;
          dynamicCards.push(
            '<div class="structured-stat-card structured-dynamic-card structured-clock-demo-card">'
            + '<div class="structured-clock-demo-copy">'
            + '<div class="label">Clock</div>'
            + '<div class="structured-clock-demo-meta">Example interactive 8-segment clock.</div>'
            + '</div>'
            + '<div class="structured-clock-demo-visual" data-clock-demo-root>'
            + renderClockDemoSvg(demoClockValue, structuredDynamicEditable)
            + '<div class="structured-clock-demo-count">' + escapeHtml(String(demoClockValue)) + ' / 8</div>'
            + '</div>'
            + '</div>'
          );
          if (ownedTechniqueLevelByKey('grim_ascendant') > 0) {
            const namedBucket = ensureStructuredDynamicBucket('named');
            const corruptionState = namedBucket.corruption && typeof namedBucket.corruption === 'object' ? namedBucket.corruption : {};
            namedBucket.corruption = {
              current: Math.max(0, parseInt(corruptionState.current || '0', 10) || 0),
              starting: 0,
            };
            dynamicCards.push(
              '<div class="structured-stat-card structured-dynamic-card">'
              + '<div class="label">Corruption</div>'
              + '<div class="structured-stat-metrics">'
              + '<div class="structured-stat-metric structured-current-metric"><span class="metric-value structured-current-value">'
              + (structuredDynamicEditable
                ? '<input type="text" inputmode="numeric" class="structured-dynamic-input" data-structured-dynamic-input="named:corruption:current" value="' + escapeHtml(String(namedBucket.corruption.current)) + '">'
                : '<span class="structured-dynamic-static">' + escapeHtml(String(namedBucket.corruption.current)) + '</span>')
              + '</span><span class="metric-key">Current</span></div>'
              + '<div class="structured-stat-metric is-starting"><span class="metric-value">0</span><span class="metric-key">Starting</span></div>'
              + '</div></div>'
            );
          }
          if (ownedTechniqueLevelByKey('blade_smith') > 0 && arsenalTechniqueNames.length) {
            const arsenalBucket = ensureStructuredDynamicBucket('arsenal');
            dynamicCards.push(
              '<div class="structured-stat-card structured-dynamic-card structured-dynamic-list-card">'
              + '<div class="label">Arsenal</div>'
              + '<div class="structured-dynamic-list">'
              + arsenalTechniqueNames.map(function (techniqueName) {
                  const techniqueKey = normalizeTechniqueKey(techniqueName);
                  const stored = Math.max(0, parseInt(arsenalBucket[techniqueKey] || '0', 10) || 0);
                  arsenalBucket[techniqueKey] = stored;
                  return '<label class="structured-dynamic-row"><span class="structured-dynamic-row-label">' + escapeHtml(techniqueName) + '</span>'
                    + (structuredDynamicEditable
                      ? '<input type="text" inputmode="numeric" class="structured-dynamic-input compact" data-structured-dynamic-input="arsenal:' + escapeHtml(techniqueKey) + '" value="' + escapeHtml(String(stored)) + '">'
                      : '<span class="structured-dynamic-static compact">' + escapeHtml(String(stored)) + '</span>')
                    + '</label>';
                }).join('')
              + '</div></div>'
            );
          }
          const potionOptions = variantEntriesFor('alchemist', 'breathe');
          if (ownedTechniqueLevelByKey('alchemist') > 0 && potionOptions.length) {
            const potionBucket = ensureStructuredDynamicBucket('potions');
            dynamicCards.push(
              '<div class="structured-stat-card structured-dynamic-card structured-dynamic-option-card">'
              + '<div class="label">Potions</div>'
              + '<div class="structured-dynamic-option-grid cols-3">'
              + potionOptions.map(function (option) {
                  const optionKey = normalizeTechniqueKey(option && option.key || option && option.label || '');
                  const stored = Math.max(0, parseInt(potionBucket[optionKey] || '0', 10) || 0);
                  potionBucket[optionKey] = stored;
                  return '<label class="structured-dynamic-row"><span class="structured-dynamic-row-label">' + escapeHtml(String(option && option.label || optionKey).trim()) + '</span>'
                    + (structuredDynamicEditable
                      ? '<input type="text" inputmode="numeric" class="structured-dynamic-input compact" data-structured-dynamic-input="potions:' + escapeHtml(optionKey) + '" value="' + escapeHtml(String(stored)) + '">'
                      : '<span class="structured-dynamic-static compact">' + escapeHtml(String(stored)) + '</span>')
                    + '</label>';
                }).join('')
              + '</div></div>'
            );
          }
          const virtuosoOptions = variantEntriesFor('virtuoso', 'breathe').slice(0, 4);
          if (ownedTechniqueLevelByKey('virtuoso') > 0 && virtuosoOptions.length) {
            const verseBucket = ensureStructuredDynamicBucket('virtuoso');
            dynamicCards.push(
              '<div class="structured-stat-card structured-dynamic-card structured-dynamic-option-card">'
              + '<div class="label">Virtuoso</div>'
              + '<div class="structured-dynamic-option-grid cols-2">'
              + virtuosoOptions.map(function (option) {
                  const optionKey = normalizeTechniqueKey(option && option.key || option && option.label || '');
                  const stored = Math.max(0, parseInt(verseBucket[optionKey] || '0', 10) || 0);
                  verseBucket[optionKey] = stored;
                  return '<label class="structured-dynamic-row"><span class="structured-dynamic-row-label">' + escapeHtml(String(option && option.label || optionKey).trim()) + '</span>'
                    + (structuredDynamicEditable
                      ? '<input type="text" inputmode="numeric" class="structured-dynamic-input compact" data-structured-dynamic-input="virtuoso:' + escapeHtml(optionKey) + '" value="' + escapeHtml(String(stored)) + '">'
                      : '<span class="structured-dynamic-static compact">' + escapeHtml(String(stored)) + '</span>')
                    + '</label>';
                }).join('')
              + '</div></div>'
            );
          }
          currentClockResourceRows().forEach(function (clock) {
            const clockBucket = ensureStructuredDynamicBucket('clocks');
            const stored = clockBucket[clock.resourceKey] && typeof clockBucket[clock.resourceKey] === 'object' ? clockBucket[clock.resourceKey] : {};
            const currentValue = Math.max(0, parseInt(stored.current != null ? stored.current : clock.startingValue, 10) || 0);
            const maxValue = Math.max(1, parseInt(stored.max != null ? stored.max : clock.maximumValue, 10) || 1);
            clockBucket[clock.resourceKey] = {
              current: currentValue,
              max: maxValue,
            };
            const widths = clockSegmentWidths(currentValue, maxValue);
            const segments = widths.map(function (width) {
              return '<div class="structured-clock-segment' + (width <= 0.001 ? ' is-empty' : '') + '"><div class="structured-clock-segment-fill" style="width:' + (width * 100).toFixed(2) + '%;"></div></div>';
            }).join('');
            clockRowsHtml.push(
              '<div class="structured-clock-row" data-clock-row="' + escapeHtml(clock.resourceKey) + '">'
              + '<div class="structured-clock-pill">'
              + '<span class="structured-clock-pill-icon" aria-hidden="true">' + structuredStatIconHtml('clock') + '</span>'
              + '<div class="structured-clock-pill-label">' + escapeHtml(clock.displayName) + '</div>'
              + '<div class="structured-clock-pill-value">'
              + '<span class="structured-clock-pill-current"><span class="structured-clock-current-field">'
              + (structuredDynamicEditable
                ? '<input type="text" inputmode="numeric" class="structured-clock-pill-edit" data-structured-dynamic-input="clock:' + escapeHtml(clock.resourceKey) + ':current" value="' + escapeHtml(String(currentValue)) + '">'
                : escapeHtml(String(currentValue)))
              + '</span></span>'
              + '<span class="structured-clock-pill-separator">/</span>'
              + '<span class="structured-clock-pill-max">' + escapeHtml(String(maxValue)) + '</span>'
              + '</div></div>'
              + '<div class="structured-clock-track" style="--clock-segments:' + escapeHtml(String(maxValue)) + ';">' + segments + '</div>'
              + '</div>'
            );
          });
          const stanceOptions = currentStanceOptions();
          if (stanceOptions.length) {
            const selectedValue = normalizeSingleLineText((state.selectedOptions || {}).active_stance || '');
            dynamicCards.push(
              '<div class="structured-stat-card structured-dynamic-card structured-dynamic-option-card active-stance-card">'
              + '<div class="label">Active Stance</div>'
              + '<div class="structured-stat-metrics"><div class="structured-stat-metric structured-current-metric"><span class="metric-value structured-current-value">'
              + (structuredDynamicEditable
                ? '<select class="record-editor-input structured-dynamic-select structured-dynamic-select-inline stance-select" data-selected-option-select="active_stance"><option value="">No Active Stance</option>'
                    + stanceOptions.map(function (option) {
                        const optionValue = String(option && option.key || '').trim();
                        return '<option value="' + escapeHtml(optionValue) + '"' + (selectedValue === optionValue ? ' selected' : '') + '>' + escapeHtml(String(option && option.label || optionValue).trim()) + '</option>';
                      }).join('')
                    + '</select>'
                : '<span class="structured-dynamic-static wide">' + escapeHtml((stanceOptions.find(function (entry) { return String(entry.key || '').trim() === selectedValue; }) || { label: 'No Active Stance' }).label || 'No Active Stance') + '</span>')
              + '</span><span class="metric-key">Selected</span></div></div>'
              + '</div>'
            );
          }
          roots.forEach(function (root) {
            root.innerHTML = dynamicCards.join('');
            root.hidden = dynamicCards.length === 0;
            root.querySelectorAll('[data-structured-dynamic-input]').forEach(function (input) {
              input.addEventListener('input', function () {
                input.value = input.value.replace(/[^0-9-]/g, '');
                const token = String(input.getAttribute('data-structured-dynamic-input') || '').trim();
                const parts = token.split(':');
                const nextValue = Math.max(0, parseInt(input.value || '0', 10) || 0);
                if (parts[0] === 'named' && parts[1]) {
                  const namedBucket = ensureStructuredDynamicBucket('named');
                  namedBucket[parts[1]] = namedBucket[parts[1]] && typeof namedBucket[parts[1]] === 'object' ? namedBucket[parts[1]] : {};
                  namedBucket[parts[1]][parts[2] || 'current'] = nextValue;
                } else if (parts[0] === 'arsenal' && parts[1]) {
                  ensureStructuredDynamicBucket('arsenal')[parts[1]] = nextValue;
                } else if (parts[0] === 'potions' && parts[1]) {
                  ensureStructuredDynamicBucket('potions')[parts[1]] = nextValue;
                } else if (parts[0] === 'virtuoso' && parts[1]) {
                  ensureStructuredDynamicBucket('virtuoso')[parts[1]] = nextValue;
                } else if (parts[0] === 'clock' && parts[1]) {
                  const clockBucket = ensureStructuredDynamicBucket('clocks');
                  clockBucket[parts[1]] = clockBucket[parts[1]] && typeof clockBucket[parts[1]] === 'object' ? clockBucket[parts[1]] : {};
                  clockBucket[parts[1]][parts[2] === 'max' ? 'max' : 'current'] = nextValue;
                }
                saveState({ immediate: true });
                renderStructuredDynamicSections();
              });
            });
            root.querySelectorAll('[data-selected-option-select]').forEach(function (select) {
              select.addEventListener('change', function () {
                state.selectedOptions[String(select.getAttribute('data-selected-option-select') || '').trim()] = normalizeSingleLineText(select.value || '');
                saveState();
                renderStructuredDynamicSections();
                renderSelectedOptionsSections();
              });
            });
            root.querySelectorAll('[data-clock-demo-segment]').forEach(function (segment) {
              const applyClockDemoSelection = function () {
                const segmentIndex = Math.max(0, Math.min(7, parseInt(segment.getAttribute('data-clock-demo-segment') || '0', 10) || 0));
                const bucket = ensureStructuredDynamicBucket('demo');
                const currentValue = Math.max(0, Math.min(8, parseInt(bucket.clock_segments || '0', 10) || 0));
                bucket.clock_segments = segmentIndex < currentValue ? segmentIndex : (segmentIndex + 1);
                saveState({ immediate: true });
                renderStructuredDynamicSections();
              };
              segment.addEventListener('click', applyClockDemoSelection);
              segment.addEventListener('keydown', function (event) {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  applyClockDemoSelection();
                }
              });
            });
          });
          clockRoots.forEach(function (root) {
            root.innerHTML = clockRowsHtml.join('');
            root.hidden = clockRowsHtml.length === 0;
            root.querySelectorAll('[data-structured-dynamic-input]').forEach(function (input) {
              input.addEventListener('input', function () {
                input.value = input.value.replace(/[^0-9-]/g, '');
                const token = String(input.getAttribute('data-structured-dynamic-input') || '').trim();
                const parts = token.split(':');
                const nextValue = Math.max(0, parseInt(input.value || '0', 10) || 0);
                if (parts[0] === 'clock' && parts[1]) {
                  const clockBucket = ensureStructuredDynamicBucket('clocks');
                  clockBucket[parts[1]] = clockBucket[parts[1]] && typeof clockBucket[parts[1]] === 'object' ? clockBucket[parts[1]] : {};
                  clockBucket[parts[1]].current = nextValue;
                }
                saveState({ immediate: true });
                renderStructuredDynamicSections();
              });
            });
          });
        };
        const renderSelectedOptionsSections = function () {
          const shells = Array.from(shell.querySelectorAll('[data-selected-options-shell]:not([data-selected-options-shell-old])'));
          const roots = Array.from(shell.querySelectorAll('[data-selected-options-root]'));
          if (!shells.length || !roots.length) {
            return;
          }
          const weaponTechniqueCatalog = techniqueCatalog.filter(isWeaponTechniqueCatalogEntry);
          const ownedWeaponNames = activeTechniqueNamesMatching(function (entry) {
            return entry.key !== 'weaponsmith' && isWeaponTechniqueName(entry.name);
          });
          const allWeaponNames = weaponTechniqueCatalog
            .map(function (entry) { return String(entry && entry.name || '').trim(); })
            .filter(function (name) { return !!name && normalizeTechniqueKey(name) !== 'weaponsmith'; });
          const dualWielderFeatures = ['Astral', 'Blazing', 'Umbral', 'Vorpal', 'Phasing', 'Whirling'];
          const dualWielderFeatureDescriptions = {
            'Astral': 'Gain Tier/2 Focus.',
            'Blazing': 'Deal Tier/2 damage to your target.',
            'Umbral': 'Teleport to a space within Tier spaces.',
            'Vorpal': 'Restore Tier/2 Health.',
            'Phasing': 'This attack ignores its target\'s Armor.',
            'Whirling': 'Move your target Tier spaces.',
          };
          const spellcrafterAugmentOptions = ['Dire Augment', 'Focused Augment', 'Wild Augment', 'Salient Augment'];
          const staticChoiceField = function (label, value, helperText, emptyText) {
            const normalizedValue = normalizeSingleLineText(value || '');
            const resolvedEmpty = String(emptyText || 'No selection recorded.').trim();
            return '<div class="record-editor-field-stack"><span class="record-editor-field-label">' + escapeHtml(String(label || '').trim()) + '</span><div class="selected-options-static-value">' + escapeHtml(normalizedValue || resolvedEmpty) + (helperText ? '<span class="mini-tag tooltip-anchor" style="margin-left:auto;">?<span class="tooltip-popout">' + escapeHtml(String(helperText || '').trim()) + '</span></span>' : '') + '</div></div>';
          };
          const sections = [];
          const spellcrafterLevel = ownedTechniqueLevelByKey('spellcrafter');
          if (spellcrafterLevel > 0) {
            sections.push(
              '<section class="structured-stat-card selected-options-section compact-stack">'
              + '<div class="selected-options-section-title">Spellcrafter</div>'
              + '<div class="record-editor-form-grid">'
              + Array.from({ length: Math.min(3, spellcrafterLevel) }).map(function (_, rawIndex) {
                  const optionIndex = rawIndex + 1;
                  const stateKey = 'spellcrafter_augment_' + String(optionIndex);
                  const selectedValue = normalizeSingleLineText((state.selectedOptions || {})[stateKey] || '');
                  return staticChoiceField(
                    'Known Augment ' + String(optionIndex),
                    selectedValue,
                    '',
                    'No augment selected.'
                  );
                }).join('')
              + '</div></section>'
            );
          }
          const bladeSmithLevel = ownedTechniqueLevelByKey('blade_smith');
          if (bladeSmithLevel > 0) {
            sections.push(
              '<section class="structured-stat-card selected-options-section">'
              + '<div class="selected-options-section-title">Blade Smith Arsenal</div>'
              + '<div class="record-editor-form-grid">'
              + Array.from({ length: Math.min(3, bladeSmithLevel) }).map(function (_, rawIndex) {
                  const optionIndex = rawIndex + 1;
                  const stateKey = 'blade_smith_arsenal_' + String(optionIndex);
                  const selectedValue = normalizeSingleLineText((state.selectedOptions || {})[stateKey] || '');
                  return staticChoiceField(
                    'Arsenal ' + String(optionIndex),
                    selectedValue,
                    '',
                    'No arsenal technique selected.'
                  );
                }).join('')
              + '</div></section>'
            );
          }
          if (ownedTechniqueLevelByKey('weaponsmith') > 0) {
            sections.push(
              '<section class="structured-stat-card selected-options-section">'
              + '<div class="selected-options-section-title">Weaponsmith</div>'
              + '<div class="record-editor-form-grid">'
              + staticChoiceField('Primary Form', normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_primary || ''), '', 'No primary form selected.')
              + staticChoiceField('Secondary Form', normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_secondary || ''), '', 'No secondary form selected.')
              + '</div></section>'
            );
          }
          if (ownedTechniqueLevelByKey('dual_wielder') >= 3) {
            sections.push(
              '<section class="structured-stat-card selected-options-section">'
              + '<div class="selected-options-section-title stack"><span>Dual</span><span>Wielder</span></div>'
              + '<div class="record-editor-form-grid">'
              + [1, 2].map(function (index) {
                  const stateKey = 'dual_wielder_feature_' + String(index);
                  return staticChoiceField(
                    'Effect ' + String(index),
                    normalizeSingleLineText((state.selectedOptions || {})[stateKey] || ''),
                    dualWielderFeatureDescriptions[normalizeSingleLineText((state.selectedOptions || {})[stateKey] || '')] || '',
                    'No effect selected.'
                  );
                }).join('')
              + '</div></section>'
            );
          }
          const warringLevel = ownedTechniqueLevelByKey('warring_ascendant');
          if (warringLevel > 0) {
            sections.push(
              '<section class="structured-stat-card selected-options-section single-column-fields">'
              + '<div class="selected-options-section-title stack"><span>Warring</span><span>Ascendant</span></div>'
              + '<div class="record-editor-form-grid">'
              + staticChoiceField('Lvl 3 Technique', normalizeSingleLineText((state.selectedOptions || {}).warring_weapon_technique || ''), '', 'No Lvl 3 technique selected.')
              + (warringLevel >= 2
                  ? staticChoiceField('Lvl 2 Technique', normalizeSingleLineText((state.selectedOptions || {}).warring_bonus_technique || ''), '', 'No Lvl 2 technique selected.')
                  : '')
              + '</div></section>'
            );
          }
          roots.forEach(function (root) {
            root.innerHTML = sections.length
              ? '<div class="selected-options-grid">' + sections.join('') + '</div>'
              : '<p class="manual-prose">No technique-driven selections are currently required.</p>';
          });
          shells.forEach(function (details) {
            if (details.dataset.selectedOptionsBound === 'true') {
              return;
            }
            details.dataset.selectedOptionsBound = 'true';
            details.addEventListener('toggle', updateSelectedOptionsShellState);
          });
          updateSelectedOptionsShellState();
        };
        const activeBoonLookup = function () {
          const allowed = new Set((state.outlooks || []).map(function (label) { return String(label || '').trim(); }));
          const map = new Map();
          allowed.forEach(function (outlook) {
            resolveBoonCatalogEntries(outlook).forEach(function (entry) {
              const name = String(entry && entry.name || '').trim();
              if (name) {
                map.set(name, Object.assign({}, entry, { outlook: outlook }));
              }
            });
          });
          return map;
        };
        const pruneBoons = function () {
          const allowedBoons = activeBoonLookup();
          state.boons = (state.boons || []).filter(function (name) {
            return allowedBoons.has(String(name || '').trim());
          });
        };
        const applyOutlooksAndBoons = function () {
          pruneBoons();
          applyRanks();
          const outlooksNode = shell.querySelector('[data-outlooks-list]');
          const boonsNode = shell.querySelector('[data-boons-list]');
          if (outlooksNode) {
            if (!(state.outlooks || []).length) {
              outlooksNode.innerHTML = '<p class="manual-prose">No outlooks were listed on the current sheet.</p>';
            } else {
              outlooksNode.innerHTML = (state.outlooks || []).map(function (outlook) {
                const desc = outlookBlurbs[outlook] || 'No outlook description was available.';
                return '<div class="boon-card"><div class="boon-name">' + escapeHtml(outlook) + '</div><div class="boon-desc">' + escapeHtml(desc) + '</div></div>';
              }).join('');
            }
          }
          if (boonsNode) {
            const lookup = activeBoonLookup();
            if (!(state.boons || []).length) {
              boonsNode.innerHTML = '<p class="manual-prose">No chosen boons were readable from the current sheet.</p>';
            } else {
              boonsNode.innerHTML = (state.boons || []).map(function (name) {
                const entry = lookup.get(String(name || '').trim()) || {};
                const outlook = String(entry.outlook || '').trim() || 'Chosen Boon';
                const desc = String(entry.description || '').trim() || 'No boon helper text was readable from the current sheet.';
                return '<details class="boon-card" open><summary class="expand-glow"><div class="boon-header"><div class="boon-name">' + escapeHtml(name) + '</div><span class="mini-tag">' + escapeHtml(outlook) + '</span></div></summary><div class="boon-desc">' + escapeHtml(desc) + '</div></details>';
              }).join('');
            }
          }
        };
        const bindInlinePersonalEditors = function () {
          shell.querySelectorAll('[data-inline-field-edit]').forEach(function (node) {
            if (node.dataset.inlineBound === 'true') {
              return;
            }
            node.dataset.inlineBound = 'true';
            node.addEventListener('focus', function () {
              const key = node.getAttribute('data-inline-field-edit') || '';
              node.dataset.previousValue = String(state.personal[key] || readEditableNodeValue(node) || '').trim();
              node.classList.add('is-editing');
              try {
                if (typeof node.select === 'function') {
                  node.select();
                } else {
                  const selection = window.getSelection();
                  const range = document.createRange();
                  range.selectNodeContents(node);
                  selection.removeAllRanges();
                  selection.addRange(range);
                }
              } catch (error) {}
            });
            node.addEventListener('keydown', function (event) {
              if (event.key === 'Enter') {
                event.preventDefault();
                node.blur();
                return;
              }
              if (event.key === 'Escape') {
                event.preventDefault();
                writeEditableNodeValue(node, node.dataset.previousValue || readEditableNodeValue(node));
                node.blur();
              }
            });
            node.addEventListener('keypress', function (event) {
              if (event.key === 'Enter') {
                event.preventDefault();
              }
            });
            node.addEventListener('beforeinput', function (event) {
              if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') {
                event.preventDefault();
              }
            });
            node.addEventListener('paste', function (event) {
              event.preventDefault();
              const clipboard = event.clipboardData || window.clipboardData;
              const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
              insertSingleLineText(node, pastedText);
            });
            node.addEventListener('drop', function (event) {
              event.preventDefault();
            });
            node.addEventListener('input', function () {
              sanitizeSingleLineEditableNode(node);
            });
            node.addEventListener('blur', function () {
              const key = node.getAttribute('data-inline-field-edit') || '';
              state.personal[key] = sanitizeSingleLineEditableNode(node) || 'Unlisted';
              node.classList.remove('is-editing');
              saveState({ immediate: true });
              applyPersonalFields();
            });
          });
        };
        const bindInlineAbilityEditors = function () {
          shell.querySelectorAll('[data-ability-text-edit]').forEach(function (node) {
            if (node.dataset.abilityTextBound === 'true') {
              return;
            }
            node.dataset.abilityTextBound = 'true';
            node.addEventListener('focus', function () {
              const key = node.getAttribute('data-ability-text-edit') || '';
              node.dataset.previousValue = normalizeMultilineText(((state.ability || {})[key] ?? readEditableNodeValue(node) ?? ''));
              node.classList.add('is-editing');
            });
            node.addEventListener('keydown', function (event) {
              if (event.key === 'Escape') {
                event.preventDefault();
                writeEditableNodeValue(node, node.dataset.previousValue || readEditableNodeValue(node));
                node.blur();
              }
            });
            node.addEventListener('paste', function (event) {
              if ('value' in node) {
                return;
              }
              event.preventDefault();
              const clipboard = event.clipboardData || window.clipboardData;
              const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
              insertSingleLineText;
              try {
                if (document.queryCommandSupported && document.queryCommandSupported('insertText')) {
                  document.execCommand('insertText', false, pastedText.replace(/\r\n/g, '\n').replace(/\r/g, '\n'));
                  return;
                }
              } catch (error) {}
              const selection = window.getSelection();
              if (!selection || !selection.rangeCount) {
                node.textContent = normalizeMultilineText((node.textContent || '') + pastedText);
                return;
              }
              const range = selection.getRangeAt(0);
              range.deleteContents();
              const textNode = document.createTextNode(pastedText.replace(/\r\n/g, '\n').replace(/\r/g, '\n'));
              range.insertNode(textNode);
              range.setStartAfter(textNode);
              range.collapse(true);
              selection.removeAllRanges();
              selection.addRange(range);
            });
            node.addEventListener('blur', function () {
              const key = node.getAttribute('data-ability-text-edit') || '';
              if (!state.ability) {
                state.ability = {};
              }
              state.ability[key] = normalizeMultilineText(readEditableNodeValue(node) || '') || (key === 'summary'
                ? 'No ability summary was readable from the current sheet.'
                : 'No additional ability notes were listed.');
              node.classList.remove('is-editing');
              saveState({ immediate: true });
              applyAbilityFields();
            });
          });
        };
        const renderRanksEditor = function (host) {
          const originalRanks = cloneValue(state.ranks || {}) || {};
          const originalAbilityWords = normalizeAbilityWordRows((state.ability || {}).keywords || []);
          const draft = {
            skills: Object.assign({}, state.ranks.skills || {}),
            abilityWords: normalizeAbilityWordRows((state.ability || {}).keywords || []),
          };
          const draftSkillSpent = function () {
            return Object.values(draft.skills || {}).reduce(function (sum, value) {
              return sum + normalizeSkillRank(value);
            }, 0);
          };
          const draftAbilitySpent = function () {
            return (draft.abilityWords || []).reduce(function (sum, entry) {
              return sum + Math.max(0, parseInt(entry && entry.cost || '0', 10) || 0);
            }, 0);
          };
          const draftSpentRanks = function () {
            return draftAbilitySpent() + draftSkillSpent();
          };
          const ensureDraftAbilityRows = function () {
            if (!Array.isArray(draft.abilityWords)) {
              draft.abilityWords = [];
            }
            if (!draft.abilityWords.length) {
              draft.abilityWords.push({ term: '', cost: 0 });
            }
          };
          const renderAbilityWordRowsHtml = function () {
            ensureDraftAbilityRows();
            return draft.abilityWords.map(function (entry, index) {
              const isOnlyRow = draft.abilityWords.length <= 1;
              return '<div class="record-editor-ability-row" data-rank-word-row="' + String(index) + '">'
                + '<input class="record-editor-word-input" type="text" value="' + escapeHtml(String(entry && entry.term || '')) + '" placeholder="Ability Word" data-rank-word-term>'
                + '<input class="record-editor-cost-input" type="number" min="0" step="1" value="' + escapeHtml(String(Math.max(0, parseInt(entry && entry.cost || '0', 10) || 0))) + '" data-rank-word-cost>'
                + '<button class="btn secondary record-editor-remove-word" type="button" data-rank-word-remove' + (isOnlyRow ? ' disabled' : '') + '>X</button>'
                + '</div>';
            }).join('');
          };
          const updateSummaryState = function () {
            const totalCap = currentRankTotalCap();
            const used = draftSpentRanks();
            const remaining = totalCap - used;
            const abilitySpent = draftAbilitySpent();
            const skillSpent = draftSkillSpent();
            const abilityMinimum = currentAbilityRankMinimum();
            const skillMinimum = currentSkillRankMinimum();
            host.querySelectorAll('[data-rank-used]').forEach(function (node) {
              node.textContent = String(used);
              const pill = node.closest('.record-editor-pill');
              if (pill) {
                pill.classList.toggle('record-editor-limit-pill', true);
                pill.classList.toggle('is-over', used > totalCap);
              }
            });
            host.querySelectorAll('[data-rank-total]').forEach(function (node) {
              node.textContent = String(totalCap);
            });
            host.querySelectorAll('[data-rank-remaining]').forEach(function (node) {
              node.textContent = String(Math.max(0, remaining));
              const pill = node.closest('.record-editor-pill');
              if (pill) {
                pill.classList.toggle('record-editor-limit-pill', true);
                pill.classList.toggle('is-over', remaining < 0);
              }
            });
            host.querySelectorAll('[data-rank-ability-spent]').forEach(function (node) {
              node.textContent = String(abilitySpent);
              const pill = node.closest('.record-editor-pill');
              if (pill) {
                pill.classList.toggle('record-editor-limit-pill', true);
                pill.classList.toggle('is-over', abilitySpent < abilityMinimum);
              }
            });
            host.querySelectorAll('[data-rank-skill-spent]').forEach(function (node) {
              node.textContent = String(skillSpent);
              const pill = node.closest('.record-editor-pill');
              if (pill) {
                pill.classList.toggle('record-editor-limit-pill', true);
                pill.classList.toggle('is-over', skillSpent < skillMinimum);
              }
            });
            host.querySelectorAll('[data-rank-ability-minimum]').forEach(function (node) {
              node.textContent = String(abilityMinimum);
            });
            host.querySelectorAll('[data-rank-skill-minimum]').forEach(function (node) {
              node.textContent = String(skillMinimum);
            });
          };
          const render = function () {
            const totalCap = currentRankTotalCap();
            const used = draftSpentRanks();
            const abilityMinimum = currentAbilityRankMinimum();
            const skillMinimum = currentSkillRankMinimum();
            host.innerHTML = '<div class="record-editor-summary">'
              + '<div class="record-editor-pill record-editor-limit-pill' + (used > totalCap ? ' is-over' : '') + '">Used <strong data-rank-used>' + escapeHtml(String(used)) + '</strong></div>'
              + '<div class="record-editor-pill">Total <strong data-rank-total>' + escapeHtml(String(totalCap)) + '</strong></div>'
              + '<div class="record-editor-pill record-editor-limit-pill' + ((totalCap - used) < 0 ? ' is-over' : '') + '">Remaining <strong data-rank-remaining>' + escapeHtml(String(Math.max(0, totalCap - used))) + '</strong></div>'
              + '</div>'
              + '<div class="record-editor-rank-layout">'
              + '<div class="record-editor-rank-column">'
              + '<div class="record-editor-section-card">'
              + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Ability Creation</div></div>'
              + '<div class="record-editor-summary"><div class="record-editor-pill record-editor-limit-pill' + (draftAbilitySpent() < abilityMinimum ? ' is-over' : '') + '">Ability Spent <strong data-rank-ability-spent>' + escapeHtml(String(draftAbilitySpent())) + '</strong></div><div class="record-editor-pill">Min Ability <strong data-rank-ability-minimum>' + escapeHtml(String(abilityMinimum)) + '</strong></div></div>'
              + '<div class="record-editor-ability-grid" data-rank-editor-ability>' + renderAbilityWordRowsHtml() + '</div>'
              + '<div class="record-editor-inline-note">Adjust the ability words and their costs here. Those costs count directly toward Used Character Ranks. Boon-granted ability-only ranks increase the minimum shown here.</div>'
              + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-rank-word-add>Add Word Row</button></div>'
              + '</div>'
              + '</div>'
              + '<div class="record-editor-rank-column">'
              + '<div class="record-editor-section-card">'
              + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Skill Allocation</div><div class="record-editor-section-meta">Color Coded By Attribute</div></div>'
              + '<div class="record-editor-summary"><div class="record-editor-pill record-editor-limit-pill' + (draftSkillSpent() < skillMinimum ? ' is-over' : '') + '">Skill Spent <strong data-rank-skill-spent>' + escapeHtml(String(draftSkillSpent())) + '</strong></div><div class="record-editor-pill">Min Skills <strong data-rank-skill-minimum>' + escapeHtml(String(skillMinimum)) + '</strong></div></div>'
              + '<div class="record-editor-grid" data-rank-editor-grid></div>'
              + '</div>'
              + '</div>'
              + '</div>'
              + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>';
            const grid = host.querySelector('[data-rank-editor-grid]');
            const rows = skillMeta.map(function (entry) {
              const key = String(entry.key || '').trim();
              return {
                key: key,
                name: String(entry.name || key).trim(),
                meta: String(entry.attribute || 'Skill').trim(),
                accent: String(entry.accent || ''),
                rank: normalizeSkillRank((draft.skills || {})[key] || 0),
              };
            });
            rows.forEach(function (entry) {
              const row = document.createElement('div');
              row.className = 'record-editor-rank-row skill-coded';
              if (entry.accent) {
                row.style.setProperty('--skill-accent', entry.accent);
              }
              row.innerHTML = '<div class="record-editor-rank-copy"><div class="record-editor-rank-name">' + escapeHtml(entry.name) + '</div><div class="record-editor-rank-meta">' + escapeHtml(entry.meta) + '</div></div>'
                + '<div class="record-editor-rank-controls">'
                + '<button class="record-editor-stepper" type="button" data-rank-step="-1">−</button>'
                + '<div class="record-editor-rank-value">' + escapeHtml(String(entry.rank)) + '</div>'
                + '<button class="record-editor-stepper" type="button" data-rank-step="1">+</button>'
                + '</div>';
              const minus = row.querySelector('[data-rank-step="-1"]');
              const plus = row.querySelector('[data-rank-step="1"]');
              minus.disabled = entry.rank <= 0;
              plus.disabled = entry.rank >= 3 || used >= totalCap;
              minus.addEventListener('click', function () {
                draft.skills[entry.key] = Math.max(0, normalizeSkillRank((draft.skills || {})[entry.key] || 0) - 1);
                render();
              });
              plus.addEventListener('click', function () {
                if (draftSpentRanks() >= totalCap) {
                  return;
                }
                draft.skills[entry.key] = Math.min(3, normalizeSkillRank((draft.skills || {})[entry.key] || 0) + 1);
                render();
              });
              grid.appendChild(row);
            });
            host.querySelectorAll('[data-rank-word-row]').forEach(function (row) {
              const index = parseInt(row.getAttribute('data-rank-word-row') || '0', 10) || 0;
              const termInput = row.querySelector('[data-rank-word-term]');
              const costInput = row.querySelector('[data-rank-word-cost]');
              const removeButton = row.querySelector('[data-rank-word-remove]');
              if (termInput) {
                termInput.addEventListener('input', function () {
                  if (!draft.abilityWords[index]) {
                    draft.abilityWords[index] = { term: '', cost: 0 };
                  }
                  draft.abilityWords[index].term = normalizeSingleLineText(termInput.value || '');
                });
              }
              if (costInput) {
                costInput.addEventListener('input', function () {
                  if (!draft.abilityWords[index]) {
                    draft.abilityWords[index] = { term: '', cost: 0 };
                  }
                  draft.abilityWords[index].cost = Math.max(0, parseInt(costInput.value || '0', 10) || 0);
                  updateSummaryState();
                });
              }
              if (removeButton) {
                removeButton.addEventListener('click', function () {
                  draft.abilityWords.splice(index, 1);
                  render();
                });
              }
            });
            const addWordButton = host.querySelector('[data-rank-word-add]');
            if (addWordButton) {
              addWordButton.addEventListener('click', function () {
                draft.abilityWords.push({ term: '', cost: 0 });
                render();
              });
            }
            updateSummaryState();
            const cancelButton = host.querySelector('[data-editor-cancel]');
            const submitButton = host.querySelector('[data-editor-submit]');
            if (cancelButton) {
              cancelButton.addEventListener('click', closeRecordEditor);
            }
            if (submitButton) {
              submitButton.addEventListener('click', function () {
                const nextAbilityWords = normalizeAbilityWordRows(draft.abilityWords || []);
                const abilitySpent = nextAbilityWords.reduce(function (sum, entry) {
                  return sum + Math.max(0, parseInt(entry && entry.cost || '0', 10) || 0);
                }, 0);
                const skillSpent = skillMeta.reduce(function (sum, entry) {
                  const key = String(entry && entry.key || '').trim();
                  if (!key) {
                    return sum;
                  }
                  return sum + normalizeSkillRank((draft.skills || {})[key] || 0);
                }, 0);
                const totalCap = currentRankTotalCap();
                const abilityMinimum = currentAbilityRankMinimum();
                const skillMinimum = currentSkillRankMinimum();
                if (abilitySpent < abilityMinimum) {
                  window.alert('Ability Creation must spend at least ' + String(abilityMinimum) + ' character ranks.');
                  return;
                }
                if (skillSpent < skillMinimum) {
                  window.alert('Skill Allocation must spend at least ' + String(skillMinimum) + ' character ranks.');
                  return;
                }
                if ((abilitySpent + skillSpent) > totalCap) {
                  window.alert('Character rank spending cannot exceed ' + String(totalCap) + ' total ranks.');
                  return;
                }
                const changes = [];
                if (JSON.stringify(originalAbilityWords) !== JSON.stringify(nextAbilityWords)) {
                  changes.push('Ability creation updated.');
                }
                skillMeta.forEach(function (entry) {
                  const key = String(entry && entry.key || '').trim();
                  if (!key) {
                    return;
                  }
                  const previousRank = normalizeSkillRank(((originalRanks || {}).skills || {})[key] || 0);
                  const nextRank = normalizeSkillRank((draft.skills || {})[key] || 0);
                  if (previousRank !== nextRank) {
                    changes.push((skillNameByKey.get(key) || key) + ': ' + rankLabel(previousRank) + ' → ' + rankLabel(nextRank));
                  }
                });
                state.ability.keywords = nextAbilityWords;
                state.ranks.skills = Object.assign({}, draft.skills || {});
                saveState();
                applyAbilityFields();
                applyRanks();
                if (changes.length) {
                  appendCharacterChangelog(characterName, {
                    summary: 'Character ranks reallocated',
                    details: changes,
                  });
                }
                closeRecordEditor();
              });
            }
          };
          render();
        };
        const renderOutlooksBoonsEditor = function (host) {
          const originalOutlooks = Array.isArray(state.outlooks) ? state.outlooks.slice() : [];
          const originalBoons = Array.isArray(state.boons) ? state.boons.slice() : [];
          const draft = {
            outlooks: Array.isArray(state.outlooks) ? state.outlooks.slice() : [],
            boons: Array.isArray(state.boons) ? state.boons.slice() : [],
          };
          let pageMode = 'outlooks';
          const draftBoonLookup = function () {
            const allowed = new Set((draft.outlooks || []).map(function (label) { return String(label || '').trim(); }));
            const map = new Map();
            allowed.forEach(function (outlook) {
              resolveBoonCatalogEntries(outlook).forEach(function (entry) {
                const name = String(entry && entry.name || '').trim();
                if (name) {
                  map.set(name, Object.assign({}, entry, { outlook: outlook }));
                }
              });
            });
            return map;
          };
          const pruneDraftBoons = function () {
            const allowedBoons = draftBoonLookup();
            draft.boons = (draft.boons || []).filter(function (name) {
              return allowedBoons.has(String(name || '').trim());
            });
          };
          const submitDraft = function () {
            const changes = [];
            const nextOutlooks = Array.isArray(draft.outlooks) ? draft.outlooks.slice() : [];
            const nextBoons = Array.isArray(draft.boons) ? draft.boons.slice() : [];
            originalOutlooks.forEach(function (outlook) {
              if (nextOutlooks.indexOf(outlook) === -1) {
                changes.push('Removed outlook: ' + outlook);
              }
            });
            nextOutlooks.forEach(function (outlook) {
              if (originalOutlooks.indexOf(outlook) === -1) {
                changes.push('Added outlook: ' + outlook);
              }
            });
            originalBoons.forEach(function (boon) {
              if (nextBoons.indexOf(boon) === -1) {
                changes.push('Removed boon: ' + boon);
              }
            });
            nextBoons.forEach(function (boon) {
              if (originalBoons.indexOf(boon) === -1) {
                changes.push('Added boon: ' + boon);
              }
            });
            state.editorFlags = Object.assign({}, state.editorFlags || {}, {
              outlooksEdited: true,
              boonsEdited: true,
            });
            state.outlooks = nextOutlooks;
            state.boons = nextBoons;
            pruneBoons();
            saveState({ immediate: true });
            applyOutlooksAndBoons();
            if (changes.length) {
              appendCharacterChangelog(characterName, {
                summary: 'Outlooks and boons updated',
                details: changes,
              });
            }
            closeRecordEditor();
          };
          const render = function () {
            pruneDraftBoons();
            const outlookCap = currentOutlookLimit();
            host.innerHTML = '<div class="record-editor-summary">'
              + '<div class="record-editor-pill">Known Outlook Slots <strong>' + escapeHtml(String(outlookCap)) + '</strong></div>'
              + '<div class="record-editor-pill">Selected Outlooks <strong>' + escapeHtml(String((draft.outlooks || []).length)) + '</strong></div>'
              + '<div class="record-editor-pill">Selected Boons <strong>' + escapeHtml(String((draft.boons || []).length)) + '</strong></div>'
              + '</div>';
            if (pageMode === 'outlooks') {
              host.innerHTML += '<div class="record-editor-step-shell">'
                + '<div class="record-editor-step-card">'
                + '<div class="record-editor-step-title">Select Outlooks</div>'
                + '<div class="record-editor-grid" data-editor-outlooks></div>'
                + '</div>'
                + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-next>Edit Boons</button></div>'
                + '</div>';
              const outlooksHost = host.querySelector('[data-editor-outlooks]');
              outlookOptions.forEach(function (outlook) {
                const checked = (draft.outlooks || []).indexOf(outlook) >= 0;
                const row = document.createElement('label');
                row.className = 'record-editor-outlook-row';
                row.innerHTML = '<input class="record-editor-check" type="checkbox"' + (checked ? ' checked' : '') + '>'
                  + '<div class="record-editor-outlook-copy"><div class="record-editor-outlook-name">' + escapeHtml(outlook) + '</div><div class="record-editor-outlook-desc">' + escapeHtml(outlookBlurbs[outlook] || 'No outlook description was available.') + '</div></div>';
                const checkbox = row.querySelector('input');
                checkbox.disabled = !checked && (draft.outlooks || []).length >= outlookCap;
                checkbox.addEventListener('change', function () {
                  if (checkbox.checked) {
                    if ((draft.outlooks || []).length >= outlookCap) {
                      checkbox.checked = false;
                      return;
                    }
                    draft.outlooks.push(outlook);
                  } else {
                    draft.outlooks = (draft.outlooks || []).filter(function (value) { return value !== outlook; });
                  }
                  render();
                });
                outlooksHost.appendChild(row);
              });
              const nextButton = host.querySelector('[data-editor-next]');
              if (nextButton) {
                nextButton.disabled = !(draft.outlooks || []).length;
                nextButton.addEventListener('click', function () {
                  pruneDraftBoons();
                  pageMode = 'boons';
                  render();
                });
              }
            } else {
              host.innerHTML += '<div class="record-editor-step-shell">'
                + '<div class="record-editor-step-card">'
                + '<div class="record-editor-step-title">Edit Boons</div>'
                + '<div class="record-editor-boon-columns" data-editor-boon-columns></div>'
                + '</div>'
                + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-back>Back</button><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>'
                + '</div>';
              const boonsHost = host.querySelector('[data-editor-boon-columns]');
              if (!(draft.outlooks || []).length) {
                boonsHost.innerHTML = '<p class="manual-prose">Select at least one outlook before editing boons.</p>';
              } else {
                (draft.outlooks || []).forEach(function (outlook) {
                  const entries = resolveBoonCatalogEntries(outlook);
                  const column = document.createElement('div');
                  column.className = 'record-editor-boon-column';
                  column.innerHTML = '<div class="record-editor-boon-column-title">' + escapeHtml(outlook) + '</div>';
                  if (!entries.length) {
                    const empty = document.createElement('p');
                    empty.className = 'manual-prose';
                    empty.textContent = 'No boon entries were available for this outlook.';
                    column.appendChild(empty);
                  } else {
                    entries.forEach(function (entry) {
                      const boonName = String(entry && entry.name || '').trim();
                      const checked = (draft.boons || []).indexOf(boonName) >= 0;
                      const card = document.createElement('details');
                      card.className = 'record-editor-boon-card';
                      card.innerHTML = '<summary><input class="record-editor-check" type="checkbox"' + (checked ? ' checked' : '') + '><div class="record-editor-boon-copy"><div class="record-editor-boon-name">' + escapeHtml(boonName) + '</div><div class="record-editor-boon-desc">Click to expand</div></div></summary>'
                        + '<div class="record-editor-boon-body">' + escapeHtml(String(entry.description || '').trim() || 'No boon description was available.') + '</div>';
                      const checkbox = card.querySelector('input');
                      checkbox.addEventListener('click', function (event) {
                        event.stopPropagation();
                      });
                      checkbox.addEventListener('change', function () {
                        if (checkbox.checked) {
                          if ((draft.boons || []).indexOf(boonName) === -1) {
                            draft.boons.push(boonName);
                          }
                        } else {
                          draft.boons = (draft.boons || []).filter(function (value) { return value !== boonName; });
                        }
                        render();
                      });
                      column.appendChild(card);
                    });
                  }
                  boonsHost.appendChild(column);
                });
              }
              const backButton = host.querySelector('[data-editor-back]');
              if (backButton) {
                backButton.addEventListener('click', function () {
                  pageMode = 'outlooks';
                  render();
                });
              }
            }
            const cancelButton = host.querySelector('[data-editor-cancel]');
            if (cancelButton) {
              cancelButton.addEventListener('click', closeRecordEditor);
            }
            const submitButton = host.querySelector('[data-editor-submit]');
            if (submitButton) {
              submitButton.addEventListener('click', submitDraft);
            }
          };
          render();
        };
        const renderAdvancementTierEditor = function (tierIndex, host) {
          const advancementShell = shell.querySelector('[data-advancement-shell]');
          if (!advancementShell || typeof advancementShell.__getTierEditorRows !== 'function') {
            host.innerHTML = '<p class="manual-prose">Advancement tier data was not available for editing.</p>'
              + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Close</button></div>';
            const closeButton = host.querySelector('[data-editor-cancel]');
            if (closeButton) {
              closeButton.addEventListener('click', closeRecordEditor);
            }
            return;
          }
          const rows = advancementShell.__getTierEditorRows(tierIndex);
          const draft = {};
          rows.forEach(function (row) {
            draft[row.slotKey] = String(row.value || '').trim();
          });
          host.innerHTML = '<div class="record-editor-summary">'
            + '<div class="record-editor-pill">Tier <strong>' + escapeHtml(String(parseInt(tierIndex, 10) + 1)) + '</strong></div>'
            + '<div class="record-editor-pill">Selected Choices <strong>' + escapeHtml(String(rows.length)) + '</strong></div>'
            + '</div>';
          if (!rows.length) {
            host.innerHTML += '<p class="manual-prose">No chosen advancements were present in this tier yet.</p>'
              + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Close</button></div>';
          } else {
            host.innerHTML += '<div class="record-editor-form-grid" data-tier-editor-grid></div>'
              + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>';
            const grid = host.querySelector('[data-tier-editor-grid]');
            rows.forEach(function (row) {
              const wrapper = document.createElement('div');
              wrapper.className = 'record-editor-form-row';
              const options = Array.isArray(row.options) ? row.options : [];
              const inputHtml = options.length
                ? '<label class="record-editor-field-stack"><span class="record-editor-field-label">Choice</span><select class="record-editor-input" data-tier-editor-choice="' + escapeHtml(row.slotKey) + '">' + options.map(function (option) {
                    const selected = String(option.value || '') === String(draft[row.slotKey] || '');
                    return '<option value="' + escapeHtml(String(option.value || '')) + '"' + (selected ? ' selected' : '') + '>' + escapeHtml(String(option.label || option.value || '')) + '</option>';
                  }).join('') + '</select></label>'
                : '<div class="record-editor-field-stack"><span class="record-editor-field-label">Choice</span><div class="record-editor-form-meta" style="padding-top:10px;">+ Character Rank</div></div>';
              wrapper.innerHTML = '<div class="record-editor-form-copy"><div class="record-editor-form-title">' + escapeHtml(row.rowLabel || 'Advancement') + '</div><div class="record-editor-form-meta">' + escapeHtml(row.choiceKind || 'choice') + '</div></div>'
                + inputHtml;
              const input = wrapper.querySelector('[data-tier-editor-choice]');
              if (input) {
                input.addEventListener('change', function () {
                  draft[row.slotKey] = String(input.value || '').trim();
                });
              }
              grid.appendChild(wrapper);
            });
          }
          const cancelButton = host.querySelector('[data-editor-cancel]');
          if (cancelButton) {
            cancelButton.addEventListener('click', closeRecordEditor);
          }
          const submitButton = host.querySelector('[data-editor-submit]');
          if (submitButton) {
            submitButton.addEventListener('click', function () {
              if (typeof advancementShell.__applyTierEditorChanges === 'function') {
                advancementShell.__applyTierEditorChanges(tierIndex, draft);
              }
              closeRecordEditor();
            });
          }
        };
        const renderAttributesEditor = function (host) {
          const attributeKeys = ['body', 'talent', 'spirit', 'mind'];
          const originalAttributes = cloneValue(state.attributes || {}) || {};
          const draft = Object.assign({}, state.attributes || {});
          host.innerHTML = '<div class="record-editor-summary">'
            + '<div class="record-editor-pill">Core Attributes <strong>Body / Talent / Spirit / Mind</strong></div>'
            + '<div class="record-editor-pill">Editable Here <strong>Base Values</strong></div>'
            + '</div>'
            + '<div class="record-editor-form-grid" data-attribute-editor-grid></div>'
            + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>';
          const grid = host.querySelector('[data-attribute-editor-grid]');
          attributeKeys.forEach(function (key) {
            const sourceRow = shell.querySelector('[data-attribute-row="' + key + '"]');
            const title = sourceRow ? String((sourceRow.querySelector('.attribute-entry-name') || { textContent: key }).textContent || key).trim() : key;
            const role = sourceRow ? String((sourceRow.querySelector('.attribute-entry-role') || { textContent: '' }).textContent || '').trim() : '';
            const row = document.createElement('div');
            row.className = 'record-editor-form-row';
            row.innerHTML = '<div class="record-editor-form-copy"><div class="record-editor-form-title">' + escapeHtml(title) + '</div><div class="record-editor-form-meta">' + escapeHtml(role || 'Core Attribute') + '</div></div>'
              + '<label class="record-editor-field-stack"><span class="record-editor-field-label">Value</span><input class="record-editor-input" type="text" inputmode="numeric" data-attribute-editor-input="' + escapeHtml(key) + '" value="' + escapeHtml(String((draft[key] ?? 0))) + '"></label>'
              + '<div class="record-editor-field-stack"><span class="record-editor-field-label">Current Sheet Role</span><div class="record-editor-form-meta" style="padding-top:10px;">' + escapeHtml(role || 'Unassigned') + '</div></div>';
            const input = row.querySelector('[data-attribute-editor-input]');
            if (input) {
              input.addEventListener('input', function () {
                input.value = input.value.replace(/[^0-9-]/g, '');
                draft[key] = parseInt(input.value || '0', 10) || 0;
              });
            }
            grid.appendChild(row);
          });
          const cancelButton = host.querySelector('[data-editor-cancel]');
          const submitButton = host.querySelector('[data-editor-submit]');
          if (cancelButton) {
            cancelButton.addEventListener('click', closeRecordEditor);
          }
          if (submitButton) {
            submitButton.addEventListener('click', function () {
              const changes = [];
              attributeKeys.forEach(function (key) {
                const previousValue = parseInt(originalAttributes[key] || '0', 10) || 0;
                const nextValue = parseInt(draft[key] || '0', 10) || 0;
                if (previousValue !== nextValue) {
                  const sourceRow = shell.querySelector('[data-attribute-row="' + key + '"]');
                  const title = sourceRow ? String((sourceRow.querySelector('.attribute-entry-name') || { textContent: key }).textContent || key).trim() : key;
                  changes.push(title + ': ' + String(previousValue) + ' → ' + String(nextValue));
                }
              });
              state.attributes = Object.assign({}, state.attributes || {}, draft);
              saveState({ immediate: true });
              applyAttributeFields();
              if (changes.length) {
                appendCharacterChangelog(characterName, {
                  summary: 'Attributes updated',
                  details: changes,
                });
              }
              closeRecordEditor();
            });
          }
        };
        const renderStructuredEditor = function (host) {
          const originalStructured = cloneValue(state.structured || {}) || {};
          const draft = cloneValue(state.structured || {}) || {};
          const parseStructuredInt = function (value, fallback) {
            const parsed = parseInt(String(value == null ? '' : value).trim(), 10);
            return Number.isNaN(parsed) ? (fallback || 0) : parsed;
          };
          const normalizeStructuredFieldValue = function (value) {
            return String(value == null ? '' : value).trim();
          };
          const renderStructuredCalcBlock = function (rows) {
            if (!Array.isArray(rows) || !rows.length) {
              return '';
            }
            return '<div class="record-editor-inline-note" style="margin-top:10px;">'
              + rows.map(function (row) {
                  return '<div class="record-editor-form-meta" style="padding-top:0;">' + escapeHtml(String(row || '').trim()) + '</div>';
                }).join('')
              + '</div>';
          };
          const structuredAttributes = function () {
            return Object.assign({}, state.attributes || {});
          };
          const parseTechniqueResourceConfiguredValueLocal = function (raw, attributes) {
            const text = String(raw || '').trim();
            if (!text) {
              return null;
            }
            if (/^-?\d+$/.test(text)) {
              return parseInt(text, 10) || 0;
            }
            const attr = attributes || {};
            const body = Math.max(0, parseInt(attr.body || '0', 10) || 0);
            const talent = Math.max(0, parseInt(attr.talent || '0', 10) || 0);
            const spirit = Math.max(0, parseInt(attr.spirit || '0', 10) || 0);
            const mind = Math.max(0, parseInt(attr.mind || '0', 10) || 0);
            switch (text.toLowerCase()) {
              case 'body':
                return body;
              case 'talent':
                return talent;
              case 'spirit':
                return spirit;
              case 'mind':
                return mind;
              case 'half_body':
                return Math.ceil(body / 2);
              case 'half_talent':
                return Math.ceil(talent / 2);
              case 'half_spirit':
                return Math.ceil(spirit / 2);
              case 'half_mind':
                return Math.ceil(mind / 2);
              case '2_plus_half_body':
                return 2 + Math.ceil(body / 2);
              case '2_plus_half_talent':
                return 2 + Math.ceil(talent / 2);
              case '2_plus_half_spirit':
                return 2 + Math.ceil(spirit / 2);
              case '2_plus_half_mind':
                return 2 + Math.ceil(mind / 2);
              default:
                return null;
            }
          };
          const shouldDisplayTechniqueResourceMaximumLocal = function (startingValue, maximumValue, payload) {
            const info = payload && typeof payload === 'object' ? payload : {};
            const trackerStyle = String(info.tracker_style || '').trim().toLowerCase();
            if (trackerStyle === 'pool') {
              return false;
            }
            if (info.always_show_max) {
              return maximumValue != null;
            }
            if (trackerStyle === 'clock') {
              return maximumValue != null;
            }
            if (maximumValue == null) {
              return false;
            }
            if (startingValue == null) {
              return true;
            }
            return Number(maximumValue) !== Number(startingValue);
          };
          const localTechniqueResourceProfile = function (name, level, attributes) {
            const techniqueKey = normalizeTechniqueKey(name || '');
            const normalizedLevel = Math.max(0, Math.min(3, parseInt(level || '0', 10) || 0));
            const entries = Array.isArray(resourceCatalog[techniqueKey]) ? resourceCatalog[techniqueKey] : [];
            const resourceEntries = entries.filter(function (entry) {
              const minimumLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
              return minimumLevel <= normalizedLevel;
            });
            if (!resourceEntries.length) {
              return null;
            }
            const directEntry = resourceEntries.reduce(function (selected, entry) {
              const resourceType = String(entry && entry.resource_type || '').trim().toLowerCase();
              const replaces = String(entry && entry.replaces_resource_key || '').trim().toLowerCase();
              const scope = String(entry && entry.scope || '').trim().toLowerCase();
              const payload = entry && typeof entry.payload === 'object' ? entry.payload : {};
              const isRelevant = resourceType === 'alt_resource' || !!replaces || scope.indexOf('transform') >= 0 || !!payload.transformation_only;
              if (!isRelevant) {
                return selected;
              }
              if (!selected) {
                return entry;
              }
              const selectedLevel = Math.max(1, parseInt(selected && selected.level || '1', 10) || 1);
              const entryLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
              return entryLevel >= selectedLevel ? entry : selected;
            }, null);
            if (!directEntry) {
              return null;
            }
            const replaces = String(directEntry.replaces_resource_key || '').trim().toLowerCase();
            const scope = String(directEntry.scope || '').trim().toLowerCase();
            const payload = directEntry && typeof directEntry.payload === 'object' ? directEntry.payload : {};
            const startingValue = parseTechniqueResourceConfiguredValueLocal(directEntry.starting_value_formula || directEntry.starting_value || '', attributes);
            const configuredMaximum = parseTechniqueResourceConfiguredValueLocal(directEntry.maximum_value_formula || directEntry.maximum_value || '', attributes);
            return {
              techniqueName: String(name || '').trim(),
              resourceName: String(directEntry.display_name || '').trim(),
              startingValue: startingValue,
              maximumValue: shouldDisplayTechniqueResourceMaximumLocal(startingValue, configuredMaximum, payload) ? configuredMaximum : null,
              replacesResourceKey: replaces,
              isTransformation: scope.indexOf('transform') >= 0 || !!payload.transformation_only || replaces === 'focus_health_overlay',
            };
          };
          const localFocusPresentation = function () {
            const attributes = structuredAttributes();
            const techniques = Array.isArray(state.techniques) ? state.techniques : [];
            const activeProfiles = techniques.map(function (entry) {
              const name = String(entry && entry.name || '').trim();
              const level = Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0));
              if (!name || level <= 0) {
                return null;
              }
              return localTechniqueResourceProfile(name, level, attributes);
            }).filter(Boolean).filter(function (profile) {
              return String(profile && profile.replacesResourceKey || '').indexOf('focus') >= 0;
            });
            const profile = activeProfiles.length ? activeProfiles[activeProfiles.length - 1] : null;
            const mindValue = Math.max(0, parseInt(attributes.mind || '0', 10) || 0);
            const spiritValue = Math.max(0, parseInt(attributes.spirit || '0', 10) || 0);
            const baseFocusFloor = 1 + Math.ceil(spiritValue / 2);
            let spellcrafterBonus = 0;
            let autophageActive = false;
            (Array.isArray(techniques) ? techniques : []).forEach(function (entry) {
              const name = String(entry && entry.name || '').trim().toLowerCase();
              const level = Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0));
              if (!name || level <= 0) {
                return;
              }
              if (name === 'spellcrafter' && level >= 2) {
                spellcrafterBonus += mindValue;
              }
              if (name === 'autophage') {
                autophageActive = true;
              }
            });
            let startingValue = profile && profile.startingValue != null ? Math.max(0, parseInt(profile.startingValue || '0', 10) || 0) : baseFocusFloor;
            let maximumValue = profile && profile.maximumValue != null ? Math.max(0, parseInt(profile.maximumValue || '0', 10) || 0) : null;
            if (spellcrafterBonus > 0) {
              startingValue += spellcrafterBonus;
            }
            if (!profile && autophageActive) {
              maximumValue = null;
              startingValue = baseFocusFloor;
            }
            return {
              label: profile && profile.resourceName ? profile.resourceName : 'Focus',
              profile: profile,
              starting: startingValue,
              maximum: maximumValue,
              spellcrafterBonus: spellcrafterBonus,
              baseFocusFloor: baseFocusFloor,
              autophageActive: autophageActive,
            };
          };
          const structuredCalcLinesFor = function (key, merged) {
            const lines = [];
            const attributes = structuredAttributes();
            const modifierValue = parseStructuredInt(merged.modifier || 0, 0);
            const currentValue = parseStructuredInt((state.structured && state.structured[key] && state.structured[key].current) || merged.current || 0, 0);
            if (key === 'health') {
              const baseMax = parseStructuredInt(merged.maximum || 0, 0);
              const focusPresentation = localFocusPresentation();
              const rawFocusBase = parseStructuredInt((((state.structured || {}).focus || {}).starting) || 0, 0);
              const autophageBonus = focusPresentation.autophageActive
                ? Math.max(0, (rawFocusBase + Math.max(0, focusPresentation.spellcrafterBonus || 0)) - focusPresentation.baseFocusFloor)
                : 0;
              lines.push('Max Health = Sheet Max ' + String(baseMax) + (autophageBonus > 0 ? ' + Autophage (' + String(autophageBonus) + ')' : '') + ' = ' + String(baseMax + autophageBonus));
              lines.push('Current Health = live value on sheet (' + String(currentValue) + ')');
              return lines;
            }
            if (key === 'focus') {
              const presentation = localFocusPresentation();
              const baseStarting = presentation.profile && presentation.profile.startingValue != null
                ? Math.max(0, parseInt(presentation.profile.startingValue || '0', 10) || 0)
                : presentation.baseFocusFloor;
              const sourceName = presentation.profile && presentation.profile.techniqueName ? presentation.profile.techniqueName : 'Default Focus';
              let startLine = 'Starting ' + presentation.label + ' = ' + sourceName + ' (' + String(baseStarting) + ')';
              if (presentation.spellcrafterBonus > 0) {
                startLine += ' + Spellcrafter II (' + String(presentation.spellcrafterBonus) + ')';
              }
              if (modifierValue) {
                startLine += ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')';
              }
              startLine += ' = ' + String(presentation.starting + modifierValue);
              lines.push(startLine);
              if (presentation.maximum != null) {
                lines.push('Max ' + presentation.label + ' = ' + String(presentation.maximum) + (modifierValue ? ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')' : '') + ' = ' + String(presentation.maximum + modifierValue));
              } else {
                lines.push('Current ' + presentation.label + ' = live value on sheet (' + String(currentValue) + ')');
              }
              return lines;
            }
            if (key === 'armor') {
              const baseArmor = parseStructuredInt(merged.starting || 0, 0);
              const bodyValue = Math.max(0, parseInt(attributes.body || '0', 10) || 0);
              const ironBodiedBonus = (Array.isArray(state.techniques) ? state.techniques : []).some(function (entry) {
                return normalizeTechniqueKey(entry && entry.name || '') === 'iron_bodied' && Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0)) >= 2;
              }) ? Math.ceil(bodyValue / 2) : 0;
              lines.push('Base Armor = Sheet Base ' + String(baseArmor) + (ironBodiedBonus > 0 ? ' + Iron Bodied II (' + String(ironBodiedBonus) + ')' : '') + (modifierValue ? ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')' : '') + ' = ' + String(baseArmor + ironBodiedBonus + modifierValue));
              lines.push('Current Armor = live value on sheet (' + String(currentValue) + ')');
              return lines;
            }
            if (key === 'speed') {
              const baseSpeed = parseStructuredInt(merged.starting || 0, 0);
              const ironBodiedMin = (Array.isArray(state.techniques) ? state.techniques : []).some(function (entry) {
                return normalizeTechniqueKey(entry && entry.name || '') === 'iron_bodied' && Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0)) >= 1;
              }) ? 3 : null;
              lines.push('Base Speed = Sheet Base ' + String(baseSpeed) + (modifierValue ? ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')' : '') + ' = ' + String(baseSpeed + modifierValue));
              lines.push('Current Speed = live value on sheet (' + String(currentValue) + ')' + (ironBodiedMin != null ? '; minimum ' + String(ironBodiedMin) + ' from Iron Bodied I before status effects.' : '.'));
              return lines;
            }
            if (key === 'evasion') {
              const baseEvasion = parseStructuredInt(merged.starting || merged.current || 0, 0);
              lines.push('Starting Evasion = Sheet Value ' + String(baseEvasion) + (modifierValue ? ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')' : '') + ' = ' + String(baseEvasion + modifierValue));
              lines.push('Current Evasion = live value on sheet (' + String(currentValue) + ')');
              return lines;
            }
            if (key === 'action points') {
              const baseAp = parseStructuredInt(merged.starting || merged.current || 0, 0);
              lines.push('Starting Action Points = Sheet Value ' + String(baseAp) + (modifierValue ? ' + Modifier (' + String(modifierValue >= 0 ? '+' + modifierValue : modifierValue) + ')' : '') + ' = ' + String(baseAp + modifierValue));
              lines.push('Current Action Points = live value on sheet (' + String(currentValue) + ')');
              return lines;
            }
            return lines;
          };
          const structuredFieldDefsFor = function (key, merged, meta) {
            const fields = [];
            const hasStarting = !!normalizeStructuredFieldValue(merged.starting || meta.starting || '');
            const hasMaximum = !!normalizeStructuredFieldValue(merged.maximum || meta.maximum || '');
            if (key === 'health') {
              fields.push({ field: 'maximum', label: 'Max Health' });
              return fields;
            }
            if (key === 'focus') {
              fields.push({ field: 'starting', label: 'Starting Focus' });
              if (normalizeStructuredFieldValue(merged.maximum || meta.maximum || '')) {
                fields.push({ field: 'maximum', label: 'Max Focus' });
              }
              return fields;
            }
            if (key === 'armor') {
              fields.push({ field: 'starting', label: 'Base Armor' });
              return fields;
            }
            if (key === 'speed') {
              fields.push({ field: 'starting', label: 'Base Speed' });
              return fields;
            }
            if (key === 'evasion') {
              fields.push({ field: 'starting', label: 'Starting Evasion' });
              return fields;
            }
            if (key === 'action points') {
              fields.push({ field: 'starting', label: 'Starting Action Points' });
              return fields;
            }
            if (hasStarting) {
              fields.push({ field: 'starting', label: 'Starting' });
            }
            if (hasMaximum) {
              fields.push({ field: 'maximum', label: 'Max' });
            }
            return fields;
          };
          const changeLabelForStructuredField = function (key, label, field) {
            if (field === 'starting') {
              if (key === 'speed') {
                return 'Base Speed';
              }
              if (key === 'armor') {
                return 'Base Armor';
              }
              if (key === 'focus') {
                return 'Starting Focus';
              }
              return label + ' Starting';
            }
            if (field === 'maximum') {
              if (key === 'health') {
                return 'Max Health';
              }
              return label + ' Max';
            }
            return label + ' ' + field;
          };
          host.innerHTML = '<div class="record-editor-summary">'
            + '<div class="record-editor-pill">Structured Attributes <strong>Persistent Values</strong></div>'
            + '<div class="record-editor-pill">Current Values <strong>Edited On Sheet</strong></div>'
            + '</div>'
            + '<div class="record-editor-inline-note">Only starting, base, and cap values that materially affect the sheet are editable here.</div>'
            + '<div class="record-editor-columns"><div class="record-editor-rank-column" data-structured-editor-grid-left></div><div class="record-editor-rank-column" data-structured-editor-grid-right></div></div>'
            + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>';
          const leftGrid = host.querySelector('[data-structured-editor-grid-left]');
          const rightGrid = host.querySelector('[data-structured-editor-grid-right]');
          const cards = [];
          structuredMeta.forEach(function (meta) {
            const key = String(meta.key || '').trim();
            if (!key) {
              return;
            }
            const merged = Object.assign({}, meta, draft[key] || {});
            if ((key === 'armor' || key === 'speed') && !String(merged.starting || '').trim()) {
              merged.starting = String(merged.current || '').trim() || '0';
            }
            const fieldDefs = structuredFieldDefsFor(key, merged, meta);
            if (!fieldDefs.length) {
              return;
            }
            const card = document.createElement('div');
            card.className = 'record-editor-section-card';
            card.innerHTML = '<div class="record-editor-section-heading"><div class="record-editor-section-title">' + escapeHtml(merged.label || key) + '</div><div class="record-editor-section-meta">Persistent Value Editor</div></div>'
              + '<div class="record-editor-form-grid">'
              + fieldDefs.map(function (fieldDef) {
                return '<label class="record-editor-field-stack"><span class="record-editor-field-label">' + escapeHtml(fieldDef.label) + '</span><input class="record-editor-input" type="text" data-structured-editor-input="' + escapeHtml(fieldDef.field) + '" value="' + escapeHtml(normalizeStructuredFieldValue(merged[fieldDef.field] || '')) + '"></label>';
              }).join('')
              + '</div>'
              + renderStructuredCalcBlock(structuredCalcLinesFor(key, merged));
            card.querySelectorAll('[data-structured-editor-input]').forEach(function (input) {
              input.addEventListener('input', function () {
                input.value = input.value.replace(/[^0-9-]/g, '');
                if (!draft[key]) {
                  draft[key] = Object.assign({}, meta);
                }
                draft[key][input.getAttribute('data-structured-editor-input') || ''] = String(input.value || '').trim();
                const nextMerged = Object.assign({}, meta, draft[key] || {});
                const calcBlock = card.querySelector('.record-editor-inline-note');
                if (calcBlock) {
                  calcBlock.innerHTML = structuredCalcLinesFor(key, nextMerged).map(function (row) {
                    return '<div class="record-editor-form-meta" style="padding-top:0;">' + escapeHtml(String(row || '').trim()) + '</div>';
                  }).join('');
                }
              });
            });
            cards.push(card);
          });
          cards.forEach(function (card, index) {
            const target = index % 2 === 0 ? leftGrid : rightGrid;
            if (target) {
              target.appendChild(card);
            }
          });
          const cancelButton = host.querySelector('[data-editor-cancel]');
          const submitButton = host.querySelector('[data-editor-submit]');
          if (cancelButton) {
            cancelButton.addEventListener('click', closeRecordEditor);
          }
          if (submitButton) {
            submitButton.addEventListener('click', function () {
              const changes = [];
              structuredMeta.forEach(function (meta) {
                const key = String(meta && meta.key || '').trim();
                if (!key) {
                  return;
                }
                const label = structuredLabelByKey.get(key) || key;
                const previous = Object.assign({}, meta, (originalStructured || {})[key] || {});
                const next = Object.assign({}, meta, (draft || {})[key] || {});
                const previousStarting = normalizeTextValue(previous.starting || '');
                const nextStarting = normalizeTextValue(next.starting || '');
                const previousMaximum = normalizeTextValue(previous.maximum || '');
                const nextMaximum = normalizeTextValue(next.maximum || '');
                if (previousStarting !== nextStarting) {
                  const fieldLabel = key === 'speed' ? 'Base Speed' : (key === 'armor' ? 'Base Armor' : (label + ' Starting'));
                  changes.push(fieldLabel + ': ' + (previousStarting || '0') + ' → ' + (nextStarting || '0'));
                }
                if (previousMaximum !== nextMaximum) {
                  const fieldLabel = key === 'health' ? 'Max Health' : (key === 'focus' ? 'Max Focus' : (label + ' Max'));
                  changes.push(fieldLabel + ': ' + (previousMaximum || '0') + ' → ' + (nextMaximum || '0'));
                }
              });
              state.structured = draft;
              saveState({ immediate: true });
              applyStructuredEditorState();
              if (changes.length) {
                appendCharacterChangelog(characterName, {
                  summary: 'Structured baselines updated',
                  details: changes,
                });
              }
              closeRecordEditor();
            });
          }
        };
        const renderPortraitEditor = function (host) {
          const originalImage = normalizeTextValue(state.image);
          let draftImage = originalImage;
          host.innerHTML = '<div class="record-editor-summary">'
            + '<div class="record-editor-pill">Paste URL <strong>or Upload</strong></div>'
            + '<div class="record-editor-pill">Drop File <strong>Anywhere In Zone</strong></div>'
            + '</div>'
            + '<div class="record-editor-form-grid">'
            + '<label class="record-editor-field-stack"><span class="record-editor-field-label">Image URL</span><input class="record-editor-input" type="url" data-portrait-url-input placeholder="https://..." value="' + escapeHtml((originalImage && !/^data:/i.test(originalImage)) ? originalImage : '') + '"></label>'
            + '<div class="record-editor-field-stack"><span class="record-editor-field-label">Upload Image</span><label class="record-editor-upload-drop" data-portrait-dropzone><strong>Drop image here</strong><span>or click to choose a file from this machine</span><input class="record-editor-file-input" type="file" accept="image/*" data-portrait-file-input></label></div>'
            + '<div class="record-editor-field-stack"><span class="record-editor-field-label">Preview</span><img class="record-editor-image-preview" data-portrait-preview src="' + escapeHtml(originalImage || 'https://placehold.co/800x960/png?text=Agent') + '" alt="Portrait preview" referrerpolicy="no-referrer"></div>'
            + '</div>'
            + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>';
          const urlInput = host.querySelector('[data-portrait-url-input]');
          const fileInput = host.querySelector('[data-portrait-file-input]');
          const dropzone = host.querySelector('[data-portrait-dropzone]');
          const preview = host.querySelector('[data-portrait-preview]');
          const refreshPreview = function () {
            if (preview) {
              preview.setAttribute('src', normalizeTextValue(draftImage) || 'https://placehold.co/800x960/png?text=Agent');
            }
          };
          const readFile = function (file) {
            return new Promise(function (resolve, reject) {
              if (!file) {
                resolve('');
                return;
              }
              const reader = new FileReader();
              reader.onload = function () {
                resolve(String(reader.result || '').trim());
              };
              reader.onerror = function () {
                reject(reader.error || new Error('Unable to read file.'));
              };
              reader.readAsDataURL(file);
            });
          };
          if (urlInput) {
            urlInput.addEventListener('input', function () {
              draftImage = normalizeTextValue(urlInput.value);
              refreshPreview();
            });
          }
          if (fileInput) {
            fileInput.addEventListener('change', function () {
              const file = fileInput.files && fileInput.files[0];
              if (!file) {
                return;
              }
              readFile(file).then(function (result) {
                draftImage = normalizeTextValue(result);
                if (urlInput) {
                  urlInput.value = '';
                }
                refreshPreview();
              }).catch(function () {});
            });
          }
          if (dropzone) {
            ['dragenter', 'dragover'].forEach(function (eventName) {
              dropzone.addEventListener(eventName, function (event) {
                event.preventDefault();
                dropzone.classList.add('is-dragover');
              });
            });
            ['dragleave', 'dragend', 'drop'].forEach(function (eventName) {
              dropzone.addEventListener(eventName, function (event) {
                event.preventDefault();
                dropzone.classList.remove('is-dragover');
              });
            });
            dropzone.addEventListener('drop', function (event) {
              const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
              if (!file) {
                return;
              }
              readFile(file).then(function (result) {
                draftImage = normalizeTextValue(result);
                if (urlInput) {
                  urlInput.value = '';
                }
                refreshPreview();
              }).catch(function () {});
            });
          }
          const cancelButton = host.querySelector('[data-editor-cancel]');
          const submitButton = host.querySelector('[data-editor-submit]');
          if (cancelButton) {
            cancelButton.addEventListener('click', closeRecordEditor);
          }
          if (submitButton) {
            submitButton.addEventListener('click', function () {
              const nextImage = normalizeTextValue(draftImage);
              const previousImage = normalizeTextValue(originalImage);
              state.image = nextImage || previousImage || 'https://placehold.co/800x960/png?text=Agent';
              saveState({ immediate: true });
              applyPersonalFields();
              if (state.image !== previousImage) {
                appendCharacterChangelog(characterName, {
                  summary: 'Character portrait updated',
                  details: [previousImage ? 'Portrait source changed.' : 'Portrait added.'],
                });
              }
              closeRecordEditor();
            });
          }
        };
        const renderBondsEditor = function (host) {
          const existingBonds = Array.from(shell.querySelectorAll('[data-tab-panel="bonds"] .bond-sheet-card .bond-sheet-name')).map(function (node) {
            return normalizeSingleLineText(node && node.textContent || '');
          }).filter(Boolean);
          host.innerHTML = '<div class="record-editor-summary-row">'
            + '<div class="rank-summary-pill"><div class="score">' + String(existingBonds.length) + '</div><div class="key">Recorded</div></div>'
            + '<div class="rank-summary-pill"><div class="score">/bond</div><div class="key">Managed</div></div>'
            + '</div>'
            + '<div class="record-editor-section-card">'
            + '<div class="record-editor-section-heading">'
            + '<div class="record-editor-section-title">Add Bond</div>'
            + '<div class="record-editor-section-meta">Bonds are still managed through the Discord /bond flow. Use that command to add or update a bond, then refresh this sheet to pull the live record.</div>'
            + '</div>'
            + '<div class="record-editor-form-grid">'
            + '<div class="record-editor-field-stack"><span class="record-editor-field-label">Current Bonds</span><div class="record-editor-static-value">' + escapeHtml(existingBonds.length ? existingBonds.join(', ') : 'No bonds are currently recorded for this character.') + '</div></div>'
            + '</div>'
            + '</div>'
            + '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-editor-cancel>Close</button></div>';
          const cancelButton = host.querySelector('[data-editor-cancel]');
          if (cancelButton) {
            cancelButton.addEventListener('click', closeRecordEditor);
          }
        };
        const renderTechniquesEditor = function (host) {
          const originalTechniques = Array.isArray(state.techniques) ? cloneValue(state.techniques) : [];
          const draft = Array.isArray(state.techniques) ? cloneValue(state.techniques) : [];
          const draftSelectedOptions = Object.assign({}, state.selectedOptions || {});
          const techniqueEditorAttributes = Object.assign({}, state.attributes || {});
          const bladeSmithTechniqueKey = normalizeTechniqueKey('Blade Smith');
          const weaponsmithTechniqueKey = normalizeTechniqueKey('Weaponsmith');
          const spellcrafterTechniqueKey = normalizeTechniqueKey('Spellcrafter');
          const spellcrafterAugmentOptions = ['Dire Augment', 'Focused Augment', 'Wild Augment', 'Salient Augment'];
          const dualWielderFeatures = ['Astral', 'Blazing', 'Umbral', 'Vorpal', 'Phasing', 'Whirling'];
          const bladeSmithArsenalStateKey = function (index) {
            return 'blade_smith_arsenal_' + String(index);
          };
          const spellcrafterAugmentStateKey = function (index) {
            return 'spellcrafter_augment_' + String(index);
          };
          const isWeaponTechniqueReference = function (reference) {
            if (!reference || typeof reference !== 'object') {
              return false;
            }
            const key = normalizeTechniqueKey(reference.key || reference.name || '');
            if (key === 'blade_smith' || key === 'weaponsmith') {
              return false;
            }
            const searchable = [
              String(reference.name || '').trim(),
              String(reference.tagline || '').trim(),
              String(reference.keywords || '').trim(),
            ].join(' ').toLowerCase();
            return searchable.indexOf('weapon') >= 0;
          };
          const isWeaponTechniqueName = function (name) {
            return isWeaponTechniqueReference(resolveTechniqueCatalogEntry(name) || {});
          };
          const weaponsmithLevelForRows = function (rows) {
            return (Array.isArray(rows) ? rows : []).reduce(function (highest, entry) {
              const name = String(entry && entry.name || '').trim();
              if (normalizeTechniqueKey(name) !== weaponsmithTechniqueKey) {
                return highest;
              }
              return Math.max(highest, normalizeTechniqueLevel(entry && entry.level || 0));
            }, 0);
          };
          const bladeSmithLevelForRows = function (rows) {
            return (Array.isArray(rows) ? rows : []).reduce(function (highest, entry) {
              const name = String(entry && entry.name || '').trim();
              if (normalizeTechniqueKey(name) !== bladeSmithTechniqueKey) {
                return highest;
              }
              return Math.max(highest, normalizeTechniqueLevel(entry && entry.level || 0));
            }, 0);
          };
          const spellcrafterLevelForRows = function (rows) {
            return (Array.isArray(rows) ? rows : []).reduce(function (highest, entry) {
              const name = String(entry && entry.name || '').trim();
              if (normalizeTechniqueKey(name) !== spellcrafterTechniqueKey) {
                return highest;
              }
              return Math.max(highest, normalizeTechniqueLevel(entry && entry.level || 0));
            }, 0);
          };
          const dualWielderLevelForRows = function (rows) {
            return (Array.isArray(rows) ? rows : []).reduce(function (highest, entry) {
              const name = String(entry && entry.name || '').trim();
              if (normalizeTechniqueKey(name) !== 'dual_wielder') {
                return highest;
              }
              return Math.max(highest, normalizeTechniqueLevel(entry && entry.level || 0));
            }, 0);
          };
          const warringLevelForRows = function (rows) {
            return (Array.isArray(rows) ? rows : []).reduce(function (highest, entry) {
              const name = String(entry && entry.name || '').trim();
              if (normalizeTechniqueKey(name) !== 'warring_ascendant') {
                return highest;
              }
              return Math.max(highest, normalizeTechniqueLevel(entry && entry.level || 0));
            }, 0);
          };
          const currentBladeSmithArsenalSelections = function (rows, excludeIndex) {
            const bladeSmithLevel = bladeSmithLevelForRows(rows);
            const names = [];
            for (let index = 1; index <= bladeSmithLevel; index += 1) {
              if (excludeIndex && index === excludeIndex) {
                continue;
              }
              const name = normalizeSingleLineText(draftSelectedOptions[bladeSmithArsenalStateKey(index)] || '');
              if (name) {
                names.push(name);
              }
            }
            return names;
          };
          const currentSpellcrafterSelections = function (rows, excludeIndex) {
            const spellcrafterLevel = spellcrafterLevelForRows(rows);
            const names = [];
            for (let index = 1; index <= spellcrafterLevel; index += 1) {
              if (excludeIndex && index === excludeIndex) {
                continue;
              }
              const name = normalizeSingleLineText(draftSelectedOptions[spellcrafterAugmentStateKey(index)] || '');
              if (name) {
                names.push(name);
              }
            }
            return names;
          };
          const scrubBladeSmithSelections = function (rows) {
            const bladeSmithLevel = bladeSmithLevelForRows(rows);
            for (let index = 1; index <= 3; index += 1) {
              const stateKey = bladeSmithArsenalStateKey(index);
              if (index > bladeSmithLevel) {
                delete draftSelectedOptions[stateKey];
                continue;
              }
              const normalized = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
              if (normalized) {
                draftSelectedOptions[stateKey] = normalized;
              } else {
                delete draftSelectedOptions[stateKey];
              }
            }
          };
          const scrubSpellcrafterSelections = function (rows) {
            const spellcrafterLevel = spellcrafterLevelForRows(rows);
            for (let index = 1; index <= 3; index += 1) {
              const stateKey = spellcrafterAugmentStateKey(index);
              if (index > spellcrafterLevel) {
                delete draftSelectedOptions[stateKey];
                continue;
              }
              const normalized = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
              if (normalized) {
                draftSelectedOptions[stateKey] = normalized;
              } else {
                delete draftSelectedOptions[stateKey];
              }
            }
          };
          const scrubDualWielderSelections = function (rows) {
            const dualWielderLevel = dualWielderLevelForRows(rows);
            for (let index = 1; index <= 2; index += 1) {
              const stateKey = 'dual_wielder_feature_' + String(index);
              if (dualWielderLevel < 3) {
                delete draftSelectedOptions[stateKey];
                continue;
              }
              const normalized = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
              if (normalized) {
                draftSelectedOptions[stateKey] = normalized;
              } else {
                delete draftSelectedOptions[stateKey];
              }
            }
          };
          const scrubWarringSelections = function (rows) {
            const warringLevel = warringLevelForRows(rows);
            if (warringLevel <= 0) {
              delete draftSelectedOptions.warring_weapon_technique;
              delete draftSelectedOptions.warring_bonus_technique;
              return;
            }
            const levelThree = normalizeSingleLineText(draftSelectedOptions.warring_weapon_technique || '');
            const levelTwo = normalizeSingleLineText(draftSelectedOptions.warring_bonus_technique || '');
            if (levelThree) {
              draftSelectedOptions.warring_weapon_technique = levelThree;
            } else {
              delete draftSelectedOptions.warring_weapon_technique;
            }
            if (warringLevel >= 2 && levelTwo) {
              draftSelectedOptions.warring_bonus_technique = levelTwo;
            } else {
              delete draftSelectedOptions.warring_bonus_technique;
            }
          };
          const scrubWeaponsmithSelections = function (rows) {
            const weaponsmithLevel = weaponsmithLevelForRows(rows);
            if (weaponsmithLevel <= 0) {
              delete draftSelectedOptions.weaponsmith_primary;
              delete draftSelectedOptions.weaponsmith_secondary;
              return;
            }
            const primary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_primary || '');
            const secondary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_secondary || '');
            if (primary) {
              draftSelectedOptions.weaponsmith_primary = primary;
            } else {
              delete draftSelectedOptions.weaponsmith_primary;
            }
            if (secondary) {
              draftSelectedOptions.weaponsmith_secondary = secondary;
            } else {
              delete draftSelectedOptions.weaponsmith_secondary;
            }
          };
          const normalizeArchetypeLabel = function (value) {
            return String(value || '').trim();
          };
          const normalizeArchetypeKey = function (value) {
            return normalizeArchetypeLabel(value).toLowerCase();
          };
          const uniqueArchetypes = function (values) {
            const seen = new Set();
            return (Array.isArray(values) ? values : []).reduce(function (rows, value) {
              const label = normalizeArchetypeLabel(value);
              const key = normalizeArchetypeKey(label);
              if (!key || seen.has(key)) {
                return rows;
              }
              seen.add(key);
              rows.push(label);
              return rows;
            }, []);
          };
          const techniqueArchetypeForName = function (name) {
            const reference = resolveTechniqueCatalogEntry(name) || {};
            return normalizeArchetypeLabel(reference.archetype || '');
          };
          const deriveTechniqueArchetypes = function (rows) {
            return uniqueArchetypes((Array.isArray(rows) ? rows : []).map(function (entry) {
              return techniqueArchetypeForName(entry && entry.name);
            })).slice(0, 3);
          };
          const allTechniqueArchetypes = uniqueArchetypes(techniqueCatalog.map(function (entry) {
            return entry && entry.archetype;
          })).sort(function (left, right) {
            return left.localeCompare(right);
          });
          const originalSelectedArchetypes = uniqueArchetypes(
            (Array.isArray(state.archetypes) ? state.archetypes : []).concat(deriveTechniqueArchetypes(originalTechniques))
          ).slice(0, 3);
          let selectedArchetypes = originalSelectedArchetypes.slice();
          let activeIndex = 0;
          let currentStep = 'techniques';
          const replaceDraftRows = function (rows) {
            draft.splice(0, draft.length, ...(Array.isArray(rows) ? rows : []));
            if (!draft.length) {
              draft.push({ name: '', level: 0 });
            }
          };
          const filteredTechniqueCatalog = function (keepName) {
            if (!selectedArchetypes.length) {
              return [];
            }
            const allowed = new Set(selectedArchetypes.map(normalizeArchetypeKey));
            const keepKey = normalizeTechniqueKey(keepName || '');
            const reservedArsenal = new Set(currentBladeSmithArsenalSelections(draft).map(normalizeTechniqueKey));
            return techniqueCatalog.filter(function (entry) {
              const name = String(entry && entry.name || '').trim();
              const key = normalizeTechniqueKey(name);
              if (reservedArsenal.has(key) && key !== keepKey) {
                return false;
              }
              return allowed.has(normalizeArchetypeKey(entry && entry.archetype));
            });
          };
          const techniqueEditorCompatibilityError = function (rows, requireComplete) {
            scrubBladeSmithSelections(rows);
            scrubSpellcrafterSelections(rows);
            scrubDualWielderSelections(rows);
            scrubWarringSelections(rows);
            scrubWeaponsmithSelections(rows);
            const incompatibility = techniqueCompatibilityError(rows, techniqueEditorAttributes);
            if (incompatibility) {
              return incompatibility;
            }
            const spellcrafterLevel = spellcrafterLevelForRows(rows);
            if (spellcrafterLevel > 0) {
              const seenAugments = new Set();
              for (let index = 1; index <= spellcrafterLevel; index += 1) {
                const augmentName = normalizeSingleLineText(draftSelectedOptions[spellcrafterAugmentStateKey(index)] || '');
                if (!augmentName) {
                  if (requireComplete) {
                    return 'Spellcrafter requires one augment choice per learned level.';
                  }
                  continue;
                }
                if (seenAugments.has(augmentName)) {
                  return 'Spellcrafter augments cannot be duplicated.';
                }
                seenAugments.add(augmentName);
                if (spellcrafterAugmentOptions.indexOf(augmentName) < 0) {
                  return 'Spellcrafter augment choices must come from the listed augment options.';
                }
              }
            }
            const dualWielderLevel = dualWielderLevelForRows(rows);
            if (dualWielderLevel >= 3) {
              for (let index = 1; index <= 2; index += 1) {
                const choice = normalizeSingleLineText(draftSelectedOptions['dual_wielder_feature_' + String(index)] || '');
                if (!choice) {
                  if (requireComplete) {
                    return 'Dual Wielder III requires both effect selections.';
                  }
                  continue;
                }
                if (dualWielderFeatures.indexOf(choice) < 0) {
                  return 'Dual Wielder III selections must come from the listed effects.';
                }
              }
            }
            const bladeSmithLevel = bladeSmithLevelForRows(rows);
            const learnedTechniqueKeys = new Set((Array.isArray(rows) ? rows : []).map(function (entry) {
              return normalizeTechniqueKey(entry && entry.name || '');
            }).filter(Boolean));
            const learnedWeaponNames = (Array.isArray(rows) ? rows : []).map(function (entry) {
              return String(entry && entry.name || '').trim();
            }).filter(function (name) {
              return !!name && normalizeTechniqueKey(name) !== 'weaponsmith' && isWeaponTechniqueName(name);
            });
            const learnedWeaponKeys = new Set(learnedWeaponNames.map(normalizeTechniqueKey));
            const weaponsmithLevel = weaponsmithLevelForRows(rows);
            if (weaponsmithLevel > 0) {
              const primary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_primary || '');
              const secondary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_secondary || '');
              if (!primary) {
                if (requireComplete) {
                  return 'Weaponsmith requires a Primary Form selection.';
                }
              } else if (!learnedWeaponKeys.has(normalizeTechniqueKey(primary))) {
                return 'Weaponsmith Primary Form must be one of the weapon techniques the character already knows.';
              }
              if (!secondary) {
                if (requireComplete) {
                  return 'Weaponsmith requires a Secondary Form selection.';
                }
              } else {
                const secondaryKey = normalizeTechniqueKey(secondary);
                if (!isWeaponTechniqueName(secondary)) {
                  return 'Weaponsmith Secondary Form must be a weapon technique.';
                }
                if (learnedTechniqueKeys.has(secondaryKey)) {
                  return 'Weaponsmith Secondary Form cannot already be learned normally.';
                }
                if (primary && normalizeTechniqueKey(primary) === secondaryKey) {
                  return 'Weaponsmith Primary and Secondary Forms cannot be the same technique.';
                }
              }
            }
            const warringLevel = warringLevelForRows(rows);
            if (warringLevel > 0) {
              const warringThree = normalizeSingleLineText(draftSelectedOptions.warring_weapon_technique || '');
              const warringTwo = normalizeSingleLineText(draftSelectedOptions.warring_bonus_technique || '');
              if (!warringThree) {
                if (requireComplete) {
                  return 'Warring Ascendant requires a Lvl 3 Technique selection.';
                }
              } else if (!isWeaponTechniqueName(warringThree)) {
                return 'Warring Ascendant Lvl 3 selection must be a weapon technique.';
              } else if (learnedTechniqueKeys.has(normalizeTechniqueKey(warringThree))) {
                return 'Warring Ascendant Lvl 3 selection cannot already be learned normally.';
              }
              if (warringLevel >= 2) {
                if (!warringTwo) {
                  if (requireComplete) {
                    return 'Warring Ascendant II requires a Lvl 2 Technique selection.';
                  }
                } else if (normalizeTechniqueKey(warringTwo) === 'warring_ascendant') {
                  return 'Warring Ascendant II cannot grant Warring Ascendant again.';
                } else if (learnedTechniqueKeys.has(normalizeTechniqueKey(warringTwo))) {
                  return 'Warring Ascendant II selection cannot already be learned normally.';
                }
              }
            }
            if (bladeSmithLevel <= 0) {
              return '';
            }
            const seenArsenal = new Set();
            for (let index = 1; index <= bladeSmithLevel; index += 1) {
              const techniqueName = normalizeSingleLineText(draftSelectedOptions[bladeSmithArsenalStateKey(index)] || '');
              if (!techniqueName) {
                if (requireComplete) {
                  return 'Blade Smith requires one additional weapon technique choice per learned level.';
                }
                continue;
              }
              const techniqueKey = normalizeTechniqueKey(techniqueName);
              if (seenArsenal.has(techniqueKey)) {
                return 'Blade Smith arsenal techniques cannot be duplicated.';
              }
              seenArsenal.add(techniqueKey);
              if (!isWeaponTechniqueName(techniqueName)) {
                return 'Blade Smith arsenal choices must be weapon techniques.';
              }
              if (learnedTechniqueKeys.has(techniqueKey)) {
                return 'A technique assigned to Blade Smith Arsenal cannot also be learned as a normal technique.';
              }
            }
            return '';
          };
          const invalidTechniqueRowsFor = function (archetypes) {
            const allowed = new Set(uniqueArchetypes(archetypes).map(normalizeArchetypeKey));
            return draft.filter(function (entry) {
              const name = String(entry && entry.name || '').trim();
              if (!name) {
                return false;
              }
              const archetype = techniqueArchetypeForName(name);
              return !allowed.has(normalizeArchetypeKey(archetype));
            });
          };
          const applySelectedArchetypes = function (nextArchetypes) {
            const normalizedNext = uniqueArchetypes(nextArchetypes).slice(0, 3);
            const invalidRows = invalidTechniqueRowsFor(normalizedNext);
            if (invalidRows.length) {
              const warning = 'Changing active archetypes will remove the following techniques because they no longer match:\n\n'
                + invalidRows.map(function (entry) {
                  return '- ' + String(entry && entry.name || '').trim();
                }).join('\n')
                + '\n\nProceed?';
              if (!window.confirm(warning)) {
                return false;
              }
              replaceDraftRows(draft.filter(function (entry) {
                const name = String(entry && entry.name || '').trim();
                if (!name) {
                  return false;
                }
                const archetype = techniqueArchetypeForName(name);
                return normalizedNext.some(function (label) {
                  return normalizeArchetypeKey(label) === normalizeArchetypeKey(archetype);
                });
              }));
            }
            selectedArchetypes = normalizedNext;
            ensureActiveIndex(draft);
            return true;
          };
          const ensureActiveIndex = function (rows) {
            const maxIndex = Math.max(0, rows.length - 1);
            if (activeIndex > maxIndex) {
              activeIndex = maxIndex;
            }
            if (activeIndex < 0) {
              activeIndex = 0;
            }
          };
          const render = function () {
            const activeTechniqueCap = currentTechniqueLevelCap();
            const rows = Array.isArray(draft) && draft.length ? draft.slice() : [{ name: '', level: 0 }];
            scrubBladeSmithSelections(rows);
            scrubSpellcrafterSelections(rows);
            scrubDualWielderSelections(rows);
            scrubWarringSelections(rows);
            const bladeSmithLevel = bladeSmithLevelForRows(rows);
            const weaponsmithLevel = weaponsmithLevelForRows(rows);
            const spellcrafterLevel = spellcrafterLevelForRows(rows);
            const dualWielderLevel = dualWielderLevelForRows(rows);
            const warringLevel = warringLevelForRows(rows);
            const hasTechniqueChoices = bladeSmithLevel > 0 || weaponsmithLevel > 0 || spellcrafterLevel > 0 || dualWielderLevel >= 3 || warringLevel > 0;
            if (!hasTechniqueChoices && currentStep !== 'techniques') {
              currentStep = 'techniques';
            }
            ensureActiveIndex(rows);
            const activeEntry = rows[activeIndex] || { name: '', level: 0 };
            const activeName = String(activeEntry && activeEntry.name || '').trim();
            const activeLevel = normalizeTechniqueLevel(activeEntry && activeEntry.level || 0);
            const activeReference = resolveTechniqueCatalogEntry(activeName) || {};
            const previewLevelIndex = Math.max(0, activeLevel - 1);
            const previewLevelName = Array.isArray(activeReference.level_names) ? String(activeReference.level_names[previewLevelIndex] || '').trim() : '';
            const previewCopy = Array.isArray(activeReference.details_by_level) ? String(activeReference.details_by_level[previewLevelIndex] || '').trim() : '';
            const previewTagline = String(activeReference.tagline || '').trim();
            const weaponTechniqueOptions = techniqueCatalog.filter(isWeaponTechniqueReference);
            const learnedTechniqueNames = rows.map(function (entry) {
              return String(entry && entry.name || '').trim();
            }).filter(Boolean);
            const learnedWeaponTechniqueNames = rows.map(function (entry) {
              return String(entry && entry.name || '').trim();
            }).filter(function (name) {
              return !!name && normalizeTechniqueKey(name) !== 'weaponsmith' && isWeaponTechniqueName(name);
            });
            const bladeSmithArsenalHtml = bladeSmithLevel > 0
              ? '<div class="record-editor-section-card">'
                  + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Blade Smith Arsenal</div><div class="record-editor-section-meta">Choose one additional weapon technique per learned Blade Smith rank. Arsenal techniques cannot also be learned normally.</div></div>'
                  + '<div class="record-editor-form-grid">'
                  + Array.from({ length: bladeSmithLevel }).map(function (_, rawIndex) {
                      const slotIndex = rawIndex + 1;
                      const stateKey = bladeSmithArsenalStateKey(slotIndex);
                      const selectedName = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                      const selectedKey = normalizeTechniqueKey(selectedName);
                      const reservedElsewhere = new Set(currentBladeSmithArsenalSelections(rows, slotIndex).map(normalizeTechniqueKey));
                      const learnedTechniqueKeys = new Set(rows.map(function (entry) {
                        return normalizeTechniqueKey(entry && entry.name || '');
                      }).filter(Boolean));
                      const optionsHtml = weaponTechniqueOptions.filter(function (entry) {
                        const name = String(entry && entry.name || '').trim();
                        const key = normalizeTechniqueKey(name);
                        if (!name) {
                          return false;
                        }
                        if (learnedTechniqueKeys.has(key) && key !== selectedKey) {
                          return false;
                        }
                        if (reservedElsewhere.has(key) && key !== selectedKey) {
                          return false;
                        }
                        return true;
                      }).map(function (entry) {
                        const name = String(entry && entry.name || '').trim();
                        return '<option value="' + escapeHtml(name) + '"' + (name === selectedName ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                      }).join('');
                      return '<label class="record-editor-field-stack"><span class="record-editor-field-label">Arsenal Technique ' + String(slotIndex) + '</span><select class="record-editor-input" data-technique-editor-arsenal="' + String(slotIndex) + '"><option value="">Select Weapon Technique...</option>' + optionsHtml + '</select></label>';
                    }).join('')
                  + '</div>'
                + '</div>'
              : '';
            const weaponsmithPrimary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_primary || '');
            const weaponsmithSecondary = normalizeSingleLineText(draftSelectedOptions.weaponsmith_secondary || '');
            const weaponsmithHtml = weaponsmithLevel > 0
              ? '<div class="record-editor-section-card">'
                  + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Weaponsmith Forms</div><div class="record-editor-section-meta">Choose one owned weapon technique as the Primary Form and one unlearned weapon technique as the Secondary Form.</div></div>'
                  + '<div class="record-editor-form-grid">'
                  + '<label class="record-editor-field-stack"><span class="record-editor-field-label">Primary Form</span><select class="record-editor-input" data-technique-editor-weaponsmith="primary"><option value="">Select Primary Form...</option>'
                      + learnedWeaponTechniqueNames.map(function (name) {
                          return '<option value="' + escapeHtml(name) + '"' + (name === weaponsmithPrimary ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                        }).join('')
                      + '</select></label>'
                  + '<label class="record-editor-field-stack"><span class="record-editor-field-label">Secondary Form</span><select class="record-editor-input" data-technique-editor-weaponsmith="secondary"><option value="">Select Secondary Form...</option>'
                      + weaponTechniqueOptions.map(function (entry) {
                          const name = String(entry && entry.name || '').trim();
                          const key = normalizeTechniqueKey(name);
                          if (!name || key === 'weaponsmith' || learnedWeaponTechniqueNames.some(function (owned) { return normalizeTechniqueKey(owned) === key; })) {
                            return '';
                          }
                          return '<option value="' + escapeHtml(name) + '"' + (name === weaponsmithSecondary ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                        }).join('')
                      + '</select></label>'
                  + '</div>'
                + '</div>'
              : '';
            const spellcrafterAugmentsHtml = spellcrafterLevel > 0
              ? '<div class="record-editor-section-card">'
                  + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Spellcrafter Augments</div><div class="record-editor-section-meta">Choose one known augment per learned Spellcrafter rank.</div></div>'
                  + '<div class="record-editor-form-grid">'
                  + Array.from({ length: spellcrafterLevel }).map(function (_, rawIndex) {
                      const slotIndex = rawIndex + 1;
                      const stateKey = spellcrafterAugmentStateKey(slotIndex);
                      const selectedValue = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                      const reservedElsewhere = new Set(currentSpellcrafterSelections(rows, slotIndex));
                      const optionsHtml = spellcrafterAugmentOptions.filter(function (label) {
                        return !reservedElsewhere.has(label) || label === selectedValue;
                      }).map(function (label) {
                        return '<option value="' + escapeHtml(label) + '"' + (label === selectedValue ? ' selected' : '') + '>' + escapeHtml(label) + '</option>';
                      }).join('');
                      return '<label class="record-editor-field-stack"><span class="record-editor-field-label">Known Augment ' + String(slotIndex) + '</span><select class="record-editor-input" data-technique-editor-spellcrafter="' + String(slotIndex) + '"><option value="">Select Augment...</option>' + optionsHtml + '</select></label>';
                    }).join('')
                  + '</div>'
                + '</div>'
              : '';
            const dualWielderHtml = dualWielderLevel >= 3
              ? '<div class="record-editor-section-card">'
                  + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Dual Wielder</div><div class="record-editor-section-meta">Choose the two effects granted by Dual Wielder III.</div></div>'
                  + '<div class="record-editor-form-grid">'
                  + [1, 2].map(function (slotIndex) {
                      const stateKey = 'dual_wielder_feature_' + String(slotIndex);
                      const selectedValue = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                      const optionsHtml = dualWielderFeatures.map(function (label) {
                        return '<option value="' + escapeHtml(label) + '"' + (label === selectedValue ? ' selected' : '') + '>' + escapeHtml(label) + '</option>';
                      }).join('');
                      return '<label class="record-editor-field-stack"><span class="record-editor-field-label">Effect ' + String(slotIndex) + '</span><select class="record-editor-input" data-technique-editor-dual-wielder="' + String(slotIndex) + '"><option value="">Select Effect...</option>' + optionsHtml + '</select></label>';
                    }).join('')
                  + '</div>'
                + '</div>'
              : '';
            const warringHtml = warringLevel > 0
              ? '<div class="record-editor-section-card">'
                  + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Warring Ascendant</div><div class="record-editor-section-meta">Choose the techniques granted by Warring Ascendant.</div></div>'
                  + '<div class="record-editor-form-grid">'
                  + '<label class="record-editor-field-stack"><span class="record-editor-field-label">Lvl 3 Technique</span><select class="record-editor-input" data-technique-editor-warring="three"><option value="">Select Weapon Technique...</option>'
                      + weaponTechniqueOptions.map(function (entry) {
                          const name = String(entry && entry.name || '').trim();
                          const key = normalizeTechniqueKey(name);
                          if (!name || learnedTechniqueNames.some(function (owned) { return normalizeTechniqueKey(owned) === key; })) {
                            return '';
                          }
                          return '<option value="' + escapeHtml(name) + '"' + (name === normalizeSingleLineText(draftSelectedOptions.warring_weapon_technique || '') ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                        }).join('')
                          + '</select></label>'
                  + (warringLevel >= 2
                      ? '<label class="record-editor-field-stack"><span class="record-editor-field-label">Lvl 2 Technique</span><select class="record-editor-input" data-technique-editor-warring="two"><option value="">Select Bonus Technique...</option>'
                          + techniqueCatalog.filter(function (entry) {
                              const name = String(entry && entry.name || '').trim();
                              return name && normalizeTechniqueKey(name) !== 'warring_ascendant' && !learnedTechniqueNames.some(function (owned) { return normalizeTechniqueKey(owned) === normalizeTechniqueKey(name); });
                            }).map(function (entry) {
                              const name = String(entry && entry.name || '').trim();
                              return '<option value="' + escapeHtml(name) + '"' + (name === normalizeSingleLineText(draftSelectedOptions.warring_bonus_technique || '') ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                            }).join('')
                          + '</select></label>'
                      : '')
                  + '</div>'
                + '</div>'
              : '';
            host.innerHTML = '<div class="record-editor-summary">'
              + '<div class="record-editor-pill">Active Techniques <strong>' + escapeHtml(String(rows.filter(function (entry) { return String(entry && entry.name || '').trim() && normalizeTechniqueLevel(entry && entry.level || 0) > 0; }).length)) + '</strong></div>'
              + '<div class="record-editor-pill">Levels Allocated <strong>' + escapeHtml(String(rows.reduce(function (sum, entry) { return sum + normalizeTechniqueLevel(entry && entry.level || 0); }, 0))) + '</strong></div>'
              + '<div class="record-editor-pill">Level Cap <strong>' + escapeHtml(String(activeTechniqueCap)) + '</strong></div>'
              + '</div>'
              + (
                currentStep === 'techniques'
                  ? (
                      '<div class="record-editor-section-card">'
                      + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Archetypes</div><div class="record-editor-section-meta">Select active archetypes to filter the available techniques.</div></div>'
                      + '<div class="record-editor-tech-archetype-bar">'
                      + allTechniqueArchetypes.map(function (label) {
                        const active = selectedArchetypes.some(function (value) { return normalizeArchetypeKey(value) === normalizeArchetypeKey(label); });
                        return '<button class="record-editor-tech-archetype-button' + (active ? ' is-active' : '') + '" type="button" data-technique-editor-archetype="' + escapeHtml(label) + '">' + escapeHtml(label) + '</button>';
                      }).join('')
                      + '</div>'
                      + '</div>'
                      + '<div class="record-editor-tech-layout">'
                      + '<div class="record-editor-tech-column" data-technique-editor-grid></div>'
                      + '<div class="record-editor-tech-column"><div class="record-editor-tech-preview">'
                      + '<div class="record-editor-tech-preview-title">' + escapeHtml(activeName || 'Select A Technique') + '</div>'
                      + '<div class="record-editor-tech-preview-meta">' + escapeHtml((String(activeReference.archetype || '').trim() || 'Unassigned') + (activeLevel > 0 ? ' // ' + techniqueRankLabel(activeLevel) : ' // Unassigned')) + '</div>'
                      + (previewTagline ? '<div class="record-editor-tech-tagline">// ' + escapeHtml(previewTagline) + '</div>' : '')
                      + '<div class="record-editor-tech-preview-copy">' + escapeHtml(
                          activeName
                            ? ((previewLevelName ? previewLevelName + '\n\n' : '') + (previewCopy || 'No technique details were available for the selected level.'))
                            : 'Select a technique on the left to preview the assigned level.'
                        ) + '</div>'
                      + '</div></div>'
                      + '</div>'
                    )
                  : (
                      '<div class="record-editor-section-card">'
                      + '<div class="record-editor-section-heading"><div class="record-editor-section-title">Required Technique Choices</div><div class="record-editor-section-meta">Complete any technique-granted selections before submitting the loadout.</div></div>'
                      + bladeSmithArsenalHtml
                      + weaponsmithHtml
                      + spellcrafterAugmentsHtml
                      + dualWielderHtml
                      + warringHtml
                      + '</div>'
                    )
              )
              + (
                currentStep === 'techniques'
                  ? '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-technique-editor-add>Add Technique</button><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>' + escapeHtml(hasTechniqueChoices ? 'Next' : 'Submit') + '</button></div>'
                  : '<div class="record-editor-inline-actions"><button class="btn secondary" type="button" data-technique-editor-back>Back</button><button class="btn secondary" type="button" data-editor-cancel>Cancel</button><button class="btn" type="button" data-editor-submit>Submit</button></div>'
              );
            const grid = host.querySelector('[data-technique-editor-grid]');
            host.querySelectorAll('[data-technique-editor-archetype]').forEach(function (button) {
              button.addEventListener('click', function () {
                const label = normalizeArchetypeLabel(button.getAttribute('data-technique-editor-archetype') || '');
                const key = normalizeArchetypeKey(label);
                const isActive = selectedArchetypes.some(function (value) {
                  return normalizeArchetypeKey(value) === key;
                });
                if (isActive) {
                  if (applySelectedArchetypes(selectedArchetypes.filter(function (value) {
                    return normalizeArchetypeKey(value) !== key;
                  }))) {
                    render();
                  }
                  return;
                }
                if (selectedArchetypes.length >= 3) {
                  window.alert('You can only keep up to three active archetypes. Remove one before adding another.');
                  return;
                }
                if (applySelectedArchetypes(selectedArchetypes.concat(label))) {
                  render();
                }
              });
            });
            host.querySelectorAll('[data-technique-editor-arsenal]').forEach(function (select) {
              select.addEventListener('change', function () {
                const slotIndex = Math.max(1, parseInt(select.getAttribute('data-technique-editor-arsenal') || '1', 10) || 1);
                const stateKey = bladeSmithArsenalStateKey(slotIndex);
                const nextValue = normalizeSingleLineText(select.value || '');
                if (nextValue) {
                  draftSelectedOptions[stateKey] = nextValue;
                } else {
                  delete draftSelectedOptions[stateKey];
                }
                render();
              });
            });
            host.querySelectorAll('[data-technique-editor-spellcrafter]').forEach(function (select) {
              select.addEventListener('change', function () {
                const slotIndex = Math.max(1, Math.min(3, parseInt(select.getAttribute('data-technique-editor-spellcrafter') || '1', 10) || 1));
                const stateKey = spellcrafterAugmentStateKey(slotIndex);
                const nextValue = normalizeSingleLineText(select.value || '');
                if (nextValue) {
                  draftSelectedOptions[stateKey] = nextValue;
                } else {
                  delete draftSelectedOptions[stateKey];
                }
                render();
              });
            });
            host.querySelectorAll('[data-technique-editor-weaponsmith]').forEach(function (select) {
              select.addEventListener('change', function () {
                const mode = String(select.getAttribute('data-technique-editor-weaponsmith') || '').trim().toLowerCase();
                const stateKey = mode === 'secondary' ? 'weaponsmith_secondary' : 'weaponsmith_primary';
                const nextValue = normalizeSingleLineText(select.value || '');
                if (nextValue) {
                  draftSelectedOptions[stateKey] = nextValue;
                } else {
                  delete draftSelectedOptions[stateKey];
                }
                render();
              });
            });
            host.querySelectorAll('[data-technique-editor-dual-wielder]').forEach(function (select) {
              select.addEventListener('change', function () {
                const slotIndex = Math.max(1, Math.min(2, parseInt(select.getAttribute('data-technique-editor-dual-wielder') || '1', 10) || 1));
                const stateKey = 'dual_wielder_feature_' + String(slotIndex);
                const nextValue = normalizeSingleLineText(select.value || '');
                if (nextValue) {
                  draftSelectedOptions[stateKey] = nextValue;
                } else {
                  delete draftSelectedOptions[stateKey];
                }
                render();
              });
            });
            host.querySelectorAll('[data-technique-editor-warring]').forEach(function (select) {
              select.addEventListener('change', function () {
                const mode = String(select.getAttribute('data-technique-editor-warring') || '').trim().toLowerCase();
                const stateKey = mode === 'two' ? 'warring_bonus_technique' : 'warring_weapon_technique';
                const nextValue = normalizeSingleLineText(select.value || '');
                if (nextValue) {
                  draftSelectedOptions[stateKey] = nextValue;
                } else {
                  delete draftSelectedOptions[stateKey];
                }
                render();
              });
            });
            rows.forEach(function (entry, index) {
              if (!grid) {
                return;
              }
              const selectedName = String(entry && entry.name || '').trim();
              const selectedLevel = normalizeTechniqueLevel(entry && entry.level || 0);
              const reference = resolveTechniqueCatalogEntry(selectedName) || {};
              const availableTechniques = filteredTechniqueCatalog(selectedName);
              const row = document.createElement('div');
              row.className = 'record-editor-tech-row' + (index === activeIndex ? ' is-active' : '');
              row.innerHTML = '<div class="record-editor-tech-topline"><div class="record-editor-tech-archetype">' + escapeHtml(String(reference.archetype || 'Unassigned').trim() || 'Unassigned') + '</div><button class="record-editor-tech-delete" type="button" data-technique-editor-delete="1" aria-label="Delete Technique">&times;</button></div>'
                + '<div class="record-editor-tech-controls"><select class="record-editor-select" data-technique-editor-name><option value="">Select Technique...</option>'
                + availableTechniques.map(function (tech) {
                  const name = String(tech && tech.name || '').trim();
                  return '<option value="' + escapeHtml(name) + '"' + (name === selectedName ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
                }).join('')
                + '</select><select class="record-editor-select" data-technique-editor-level' + (selectedName ? '' : ' disabled') + '><option value=""' + (selectedLevel <= 0 ? ' selected' : '') + ' disabled>Choose Rank...</option><option value="1"' + (selectedLevel === 1 ? ' selected' : '') + '>Rank I</option><option value="2"' + (selectedLevel === 2 ? ' selected' : '') + '>Rank II</option><option value="3"' + (selectedLevel === 3 ? ' selected' : '') + '>Rank III</option></select></div>'
                + '<div class="record-editor-tech-tagline">' + escapeHtml(String(reference.tagline || (selectedArchetypes.length ? 'Choose a technique and assign its rank here.' : 'Activate at least one archetype above to choose techniques.')).trim()) + '</div>';
              const nameSelect = row.querySelector('[data-technique-editor-name]');
              const levelSelect = row.querySelector('[data-technique-editor-level]');
              const deleteButton = row.querySelector('[data-technique-editor-delete]');
              row.addEventListener('click', function (event) {
                if (event.target && typeof event.target.closest === 'function' && (event.target.closest('select') || event.target.closest('[data-technique-editor-delete]'))) {
                  return;
                }
                if (activeIndex !== index) {
                  activeIndex = index;
                  render();
                }
              });
              const commit = function (source) {
                activeIndex = index;
                const nextName = String(nameSelect.value || '').trim();
                let nextLevel = 0;
                if (nextName) {
                  nextLevel = normalizeTechniqueLevel(levelSelect.value || (source === 'name' ? '1' : (draft[index] && draft[index].level || 1)));
                  if (nextLevel <= 0) {
                    nextLevel = 1;
                  }
                }
                draft[index] = {
                  name: nextName,
                  level: nextLevel,
                };
                const incompatibility = techniqueEditorCompatibilityError(draft, false);
                if (incompatibility) {
                  draft[index] = {
                    name: String(entry && entry.name || '').trim(),
                    level: normalizeTechniqueLevel(entry && entry.level || 0),
                  };
                  window.alert(incompatibility);
                  render();
                  return;
                }
                render();
              };
              nameSelect.addEventListener('change', function () {
                commit('name');
              });
              levelSelect.addEventListener('change', function () {
                commit('level');
              });
              if (deleteButton) {
                deleteButton.addEventListener('click', function (event) {
                  event.preventDefault();
                  event.stopPropagation();
                  const techniqueName = String(nameSelect.value || '').trim() || 'this technique';
                  if (!window.confirm('Remove ' + techniqueName + ' from the character?')) {
                    return;
                  }
                  draft.splice(index, 1);
                  if (!draft.length) {
                    draft.push({ name: '', level: 0 });
                  }
                  if (activeIndex >= draft.length) {
                    activeIndex = Math.max(0, draft.length - 1);
                  }
                  render();
                });
              }
              grid.appendChild(row);
            });
            const addButton = host.querySelector('[data-technique-editor-add]');
            if (addButton) {
              addButton.addEventListener('click', function () {
                draft.push({ name: '', level: 0 });
                activeIndex = draft.length - 1;
                render();
              });
            }
            const backButton = host.querySelector('[data-technique-editor-back]');
            if (backButton) {
              backButton.addEventListener('click', function () {
                currentStep = 'techniques';
                render();
              });
            }
            const cancelButton = host.querySelector('[data-editor-cancel]');
            const submitButton = host.querySelector('[data-editor-submit]');
            if (cancelButton) {
              cancelButton.addEventListener('click', closeRecordEditor);
            }
            if (submitButton) {
              submitButton.addEventListener('click', function () {
                if (currentStep === 'techniques' && hasTechniqueChoices) {
                  const incompatibility = techniqueEditorCompatibilityError(draft, false);
                  if (incompatibility) {
                    window.alert(incompatibility);
                    return;
                  }
                  currentStep = 'options';
                  render();
                  return;
                }
                const incompatibility = techniqueEditorCompatibilityError(draft, true);
                if (incompatibility) {
                  window.alert(incompatibility);
                  return;
                }
                const nextTechniques = draft
                  .map(function (entry) {
                    return {
                      name: String(entry && entry.name || '').trim(),
                      level: normalizeTechniqueLevel(entry && entry.level || 0),
                    };
                  })
                  .filter(function (entry) {
                    return entry.name || entry.level > 0;
                  });
                const previousRows = (Array.isArray(originalTechniques) ? originalTechniques : [])
                  .map(function (entry) {
                    return {
                      name: String(entry && entry.name || '').trim(),
                      level: normalizeTechniqueLevel(entry && entry.level || 0),
                    };
                  })
                  .filter(function (entry) {
                    return entry.name && entry.level > 0;
                  });
                const nextRows = nextTechniques
                  .map(function (entry) {
                    return {
                      name: String(entry && entry.name || '').trim(),
                      level: normalizeTechniqueLevel(entry && entry.level || 0),
                    };
                  })
                  .filter(function (entry) {
                    return entry.name && entry.level > 0;
                  });
                const previousMap = new Map();
                previousRows.forEach(function (entry) {
                  previousMap.set(entry.name.toLowerCase(), entry);
                });
                const nextMap = new Map();
                nextRows.forEach(function (entry) {
                  nextMap.set(entry.name.toLowerCase(), entry);
                });
                const changes = [];
                previousRows.forEach(function (entry) {
                  if (!nextMap.has(entry.name.toLowerCase())) {
                    changes.push('Removed technique: ' + entry.name);
                  }
                });
                nextRows.forEach(function (entry) {
                  const previous = previousMap.get(entry.name.toLowerCase());
                  if (!previous) {
                    changes.push('Added technique: ' + entry.name + ' (' + techniqueRankLabel(entry.level) + ')');
                    return;
                  }
                  if (previous.level !== entry.level) {
                    changes.push(entry.name + ': ' + techniqueRankLabel(previous.level) + ' → ' + techniqueRankLabel(entry.level));
                  }
                });
                if (!changes.length && JSON.stringify(previousRows) !== JSON.stringify(nextRows)) {
                  changes.push('Technique loadout order updated.');
                }
                const normalizedOriginalArchetypes = originalSelectedArchetypes.map(normalizeArchetypeKey);
                const normalizedNextArchetypes = selectedArchetypes.map(normalizeArchetypeKey);
                if (JSON.stringify(normalizedOriginalArchetypes) !== JSON.stringify(normalizedNextArchetypes)) {
                  changes.unshift('Active archetypes updated: ' + (selectedArchetypes.join(', ') || 'None'));
                }
                const nextSelectedOptions = Object.assign({}, state.selectedOptions || {}, draftSelectedOptions);
                const nextBladeSmithLevel = bladeSmithLevelForRows(nextRows);
                for (let index = 1; index <= 3; index += 1) {
                  const stateKey = bladeSmithArsenalStateKey(index);
                  const nextValue = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                  if (index <= nextBladeSmithLevel && nextValue) {
                    nextSelectedOptions[stateKey] = nextValue;
                  } else {
                    delete nextSelectedOptions[stateKey];
                  }
                }
                const nextSpellcrafterLevel = spellcrafterLevelForRows(nextRows);
                for (let index = 1; index <= 3; index += 1) {
                  const stateKey = spellcrafterAugmentStateKey(index);
                  const nextValue = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                  if (index <= nextSpellcrafterLevel && nextValue) {
                    nextSelectedOptions[stateKey] = nextValue;
                  } else {
                    delete nextSelectedOptions[stateKey];
                  }
                }
                const nextDualWielderLevel = dualWielderLevelForRows(nextRows);
                for (let index = 1; index <= 2; index += 1) {
                  const stateKey = 'dual_wielder_feature_' + String(index);
                  const nextValue = normalizeSingleLineText(draftSelectedOptions[stateKey] || '');
                  if (nextDualWielderLevel >= 3 && nextValue) {
                    nextSelectedOptions[stateKey] = nextValue;
                  } else {
                    delete nextSelectedOptions[stateKey];
                  }
                }
                const nextWarringLevel = warringLevelForRows(nextRows);
                const nextWarringThree = normalizeSingleLineText(draftSelectedOptions.warring_weapon_technique || '');
                const nextWarringTwo = normalizeSingleLineText(draftSelectedOptions.warring_bonus_technique || '');
                if (nextWarringLevel > 0 && nextWarringThree) {
                  nextSelectedOptions.warring_weapon_technique = nextWarringThree;
                } else {
                  delete nextSelectedOptions.warring_weapon_technique;
                }
                if (nextWarringLevel >= 2 && nextWarringTwo) {
                  nextSelectedOptions.warring_bonus_technique = nextWarringTwo;
                } else {
                  delete nextSelectedOptions.warring_bonus_technique;
                }
                const previousArsenal = [1, 2, 3].map(function (index) {
                  return normalizeSingleLineText((state.selectedOptions || {})[bladeSmithArsenalStateKey(index)] || '');
                }).filter(Boolean);
                const nextArsenal = [1, 2, 3].map(function (index) {
                  return normalizeSingleLineText(nextSelectedOptions[bladeSmithArsenalStateKey(index)] || '');
                }).filter(Boolean);
                if (JSON.stringify(previousArsenal) !== JSON.stringify(nextArsenal)) {
                  changes.push('Blade Smith Arsenal: ' + (nextArsenal.length ? nextArsenal.join(', ') : 'Cleared'));
                }
                const previousAugments = [1, 2, 3].map(function (index) {
                  return normalizeSingleLineText((state.selectedOptions || {})[spellcrafterAugmentStateKey(index)] || '');
                }).filter(Boolean);
                const nextAugments = [1, 2, 3].map(function (index) {
                  return normalizeSingleLineText(nextSelectedOptions[spellcrafterAugmentStateKey(index)] || '');
                }).filter(Boolean);
                if (JSON.stringify(previousAugments) !== JSON.stringify(nextAugments)) {
                  changes.push('Spellcrafter Augments: ' + (nextAugments.length ? nextAugments.join(', ') : 'Cleared'));
                }
                const previousWeaponsmithForms = [
                  normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_primary || ''),
                  normalizeSingleLineText((state.selectedOptions || {}).weaponsmith_secondary || ''),
                ].filter(Boolean);
                const nextWeaponsmithForms = [
                  normalizeSingleLineText(nextSelectedOptions.weaponsmith_primary || ''),
                  normalizeSingleLineText(nextSelectedOptions.weaponsmith_secondary || ''),
                ].filter(Boolean);
                if (JSON.stringify(previousWeaponsmithForms) !== JSON.stringify(nextWeaponsmithForms)) {
                  changes.push('Weaponsmith Forms: ' + (nextWeaponsmithForms.length ? nextWeaponsmithForms.join(', ') : 'Cleared'));
                }
                const previousDualWielder = [1, 2].map(function (index) {
                  return normalizeSingleLineText((state.selectedOptions || {})['dual_wielder_feature_' + String(index)] || '');
                }).filter(Boolean);
                const nextDualWielder = [1, 2].map(function (index) {
                  return normalizeSingleLineText(nextSelectedOptions['dual_wielder_feature_' + String(index)] || '');
                }).filter(Boolean);
                if (JSON.stringify(previousDualWielder) !== JSON.stringify(nextDualWielder)) {
                  changes.push('Dual Wielder Effects: ' + (nextDualWielder.length ? nextDualWielder.join(', ') : 'Cleared'));
                }
                const previousWarring = [
                  normalizeSingleLineText((state.selectedOptions || {}).warring_weapon_technique || ''),
                  normalizeSingleLineText((state.selectedOptions || {}).warring_bonus_technique || ''),
                ].filter(Boolean);
                const nextWarring = [
                  normalizeSingleLineText(nextSelectedOptions.warring_weapon_technique || ''),
                  normalizeSingleLineText(nextSelectedOptions.warring_bonus_technique || ''),
                ].filter(Boolean);
                if (JSON.stringify(previousWarring) !== JSON.stringify(nextWarring)) {
                  changes.push('Warring Ascendant Choices: ' + (nextWarring.length ? nextWarring.join(', ') : 'Cleared'));
                }
                closeRecordEditor();
                state.techniques = nextTechniques;
                state.archetypes = selectedArchetypes.slice();
                state.selectedOptions = nextSelectedOptions;
                syncTechniqueDrivenStructuredState(previousRows, nextRows);
                saveState({ immediate: true });
                applyStructuredEditorState();
                applyTechniques();
                renderSelectedOptionsSections();
                if (changes.length) {
                  try {
                    appendCharacterChangelog(characterName, {
                      summary: 'Technique loadout updated',
                      details: changes,
                    });
                  } catch (error) {}
                }
              });
            }
          };
          render();
        };
        const openCharacterRecordEditor = function (mode) {
          const normalizedMode = String(mode || '').trim();
          if (normalizedMode === 'ranks') {
            openRecordEditor('Character Ranks', renderRanksEditor);
            return true;
          }
          if (normalizedMode === 'attributes') {
            openRecordEditor('Attributes', renderAttributesEditor);
            return true;
          }
          if (normalizedMode === 'outlooks-boons') {
            openRecordEditor('Outlooks & Boons', renderOutlooksBoonsEditor);
            return true;
          }
          if (normalizedMode === 'bonds') {
            openRecordEditor('Bonds', renderBondsEditor);
            return true;
          }
          if (normalizedMode.indexOf('advancement-tier:') === 0) {
            const tierIndex = String(normalizedMode.split(':')[1] || '').trim();
            openRecordEditor('Advancement Tier', function (host) {
              renderAdvancementTierEditor(tierIndex, host);
            });
            return true;
          }
          if (normalizedMode === 'structured') {
            openRecordEditor('Structured Attributes', renderStructuredEditor);
            return true;
          }
          if (normalizedMode === 'portrait') {
            openRecordEditor('Character Portrait', renderPortraitEditor);
            return true;
          }
          if (normalizedMode === 'techniques') {
            openRecordEditor('Techniques', renderTechniquesEditor);
            return true;
          }
          return false;
        };
        shell.__openCharacterRecordEditor = openCharacterRecordEditor;
        bindInlinePersonalEditors();
        bindInlineAbilityEditors();
        shell.querySelectorAll('[data-structured-modifier-edit]').forEach(function (input) {
          if (input.dataset.structuredModifierBound === 'true') {
            return;
          }
          input.dataset.structuredModifierBound = 'true';
          input.addEventListener('focus', function () {
            const key = String(input.getAttribute('data-structured-modifier-edit') || '').trim();
            const currentModifier = parseInt((((state.structured || {})[key] || {}).modifier || '0'), 10) || 0;
            input.dataset.previousValue = formatSignedModifier(currentModifier);
            const parent = input.parentElement;
            if (parent) {
              parent.classList.add('is-editing');
            }
            try {
              input.select();
            } catch (error) {}
          });
          input.addEventListener('keydown', function (event) {
            if (event.key === 'Enter') {
              event.preventDefault();
              input.blur();
              return;
            }
            if (event.key === 'Escape') {
              event.preventDefault();
              writeEditableNodeValue(input, input.dataset.previousValue || '+0');
              input.blur();
            }
          });
          input.addEventListener('keypress', function (event) {
            if (event.key === 'Enter') {
              event.preventDefault();
            }
          });
          input.addEventListener('beforeinput', function (event) {
            if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') {
              event.preventDefault();
            }
          });
          input.addEventListener('paste', function (event) {
            event.preventDefault();
            const clipboard = event.clipboardData || window.clipboardData;
            const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
            insertSanitizedEditableText(input, pastedText, sanitizeSignedNumericEditableText);
          });
          input.addEventListener('drop', function (event) {
            event.preventDefault();
          });
          input.addEventListener('input', function () {
            sanitizeSignedNumericEditableNode(input);
            const key = String(input.getAttribute('data-structured-modifier-edit') || '').trim();
            if (!key) {
              return;
            }
            const modifierValue = parseInt(readEditableNodeValue(input).trim(), 10);
            if (!state.structured[key] || typeof state.structured[key] !== 'object') {
              state.structured[key] = {};
            }
            state.structured[key].modifier = String(Number.isNaN(modifierValue) ? 0 : modifierValue);
            applyStructuredEditorState();
            refreshStructuredShells({ immediate: true });
            saveState({ immediate: true });
          });
          input.addEventListener('blur', function () {
            const key = String(input.getAttribute('data-structured-modifier-edit') || '').trim();
            const previousValue = parseInt(String(input.dataset.previousValue || '+0').trim(), 10);
            const typedValue = parseInt(sanitizeSignedNumericEditableNode(input), 10);
            const nextModifier = Number.isNaN(typedValue) ? (Number.isNaN(previousValue) ? 0 : previousValue) : typedValue;
            if (!state.structured[key] || typeof state.structured[key] !== 'object') {
              state.structured[key] = {};
            }
            state.structured[key].modifier = String(nextModifier);
            writeEditableNodeValue(input, formatSignedModifier(nextModifier));
            const parent = input.parentElement;
            if (parent) {
              parent.classList.remove('is-editing');
            }
            applyStructuredEditorState();
            refreshStructuredShells({ immediate: true });
            saveState({ immediate: true });
          });
        });
        shell.querySelectorAll('[data-record-editor-open]').forEach(function (button) {
          if (button.dataset.recordEditorBound === 'true') {
            return;
          }
          button.dataset.recordEditorBound = 'true';
          button.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            openCharacterRecordEditor(button.getAttribute('data-record-editor-open') || '');
          });
        });
        const advancementShell = shell.querySelector('[data-advancement-shell]');
        if (advancementShell && advancementShell.__advancementEffects) {
          shell.__applyAdvancementEffects(advancementShell.__advancementEffects);
        }
        applyPersonalFields();
        applyAttributeFields();
        applyAbilityFields();
        applyRanks();
        applyOutlooksAndBoons();
        applyStructuredEditorState();
        applyTechniques();
        applyJournal();
        applyChangelog();
        shell.dataset.characterEditorBound = 'true';
        const pendingEditorMode = String(shell.dataset.pendingRecordEditorMode || '').trim();
        if (pendingEditorMode) {
          shell.dataset.pendingRecordEditorMode = '';
          window.setTimeout(function () {
            try {
              openCharacterRecordEditor(pendingEditorMode);
            } catch (error) {
              captureDebugError('openPendingRecordEditor', error);
            }
          }, 0);
        }
        } catch (error) {
          shell.dataset.characterEditorBound = '';
          throw error;
        } finally {
          shell.dataset.characterEditorInitializing = '';
        }
      };
      window.__altimitInitCharacterEditorShell = initCharacterEditorShell;
      const syncStatusGridWidths = function (scope) {
        const root = scope || document;
        root.querySelectorAll('.status-grid').forEach(function (grid) {
          if (!grid.offsetParent) {
            return;
          }
          const rows = Array.from(grid.querySelectorAll('.status-row'));
          if (!rows.length) {
            grid.style.removeProperty('--status-pill-width');
            return;
          }
          const previousWidth = grid.style.getPropertyValue('--status-pill-width');
          grid.style.removeProperty('--status-pill-width');
          let maxWidth = 0;
          rows.forEach(function (row) {
            row.style.width = 'auto';
            const width = Math.ceil(row.getBoundingClientRect().width);
            if (width > maxWidth) {
              maxWidth = width;
            }
          });
          if (maxWidth > 0) {
            grid.style.setProperty('--status-pill-width', maxWidth + 'px');
          } else if (previousWidth) {
            grid.style.setProperty('--status-pill-width', previousWidth);
          }
        });
      };
      const syncStatusRowStates = function (scope) {
        const root = scope || document;
        root.querySelectorAll('.status-row').forEach(function (row) {
          const checkbox = row.querySelector('input[type="checkbox"]');
          row.classList.toggle('is-active', !!(checkbox && checkbox.checked));
        });
      };
      const initStructuredStatShell = function (shell) {
        if (!shell || shell.dataset.structuredBound === 'true') {
          return;
        }
        if (shell.parentElement && shell.parentElement.closest('[data-structured-shell]')) {
          return;
        }
        shell.dataset.structuredBound = 'true';
        const characterName = shell.getAttribute('data-character-name') || 'unknown';
        const characterScope = shell.closest('[data-character-editor-shell]') || document;
        const manageMode = String(characterScope.getAttribute ? (characterScope.getAttribute('data-character-manage-mode') || '') : '').trim().toLowerCase() === 'true';
        const storageKey = 'altimit-structured::' + characterName;
        const editorStorageKey = 'altimit-character-editor::' + characterName;
        let savedState = {};
        try {
          const raw = window.localStorage.getItem(storageKey);
          savedState = raw ? JSON.parse(raw) || {} : {};
        } catch (error) {
          savedState = {};
        }
        const parseEditorState = function () {
          const node = characterScope.querySelector('[data-character-editor-state]');
          if (!node) {
            return {};
          }
          try {
            return JSON.parse(node.textContent || '') || {};
          } catch (error) {
            return {};
          }
        };
        const initialEditorState = parseEditorState();
        const initialStructuredState = initialEditorState && typeof initialEditorState.structured === 'object' && initialEditorState.structured
          ? initialEditorState.structured
          : {};
        const statNodes = Array.from(shell.querySelectorAll('[data-structured-stat]'));
        const proxyNodes = Array.from(characterScope.querySelectorAll('[data-structured-proxy]'));
        const statNodeMap = {};
        const state = {};
        statNodes.forEach(function (node) {
          const key = String(node.getAttribute('data-structured-stat') || '').trim();
          if (!key) {
            return;
          }
          statNodeMap[key] = node;
          const initial = key === 'speed' && node.getAttribute('data-base')
            ? (parseInt(node.getAttribute('data-base') || '0', 10) || 0)
            : (parseInt(node.getAttribute('data-current') || '0', 10) || 0);
          const initialStructured = Object(initialStructuredState)[key] || {};
          const persistedCurrent = String(initialStructured.current ?? initialStructured.starting ?? '').trim();
          state[key] = persistedCurrent !== ''
            ? (parseInt(persistedCurrent, 10) || 0)
            : (Object.prototype.hasOwnProperty.call(savedState, key)
              ? (parseInt(savedState[key], 10) || 0)
              : initial);
        });
        proxyNodes.forEach(function (node) {
          const key = String(node.getAttribute('data-structured-proxy') || '').trim();
          if (!key || Object.prototype.hasOwnProperty.call(state, key)) {
            return;
          }
          const initialStructured = Object(initialStructuredState)[key] || {};
          const proxyDisplay = node.querySelector('[data-structured-proxy-display]');
          const proxyInitial = proxyDisplay
            ? (parseInt(readEditableNodeValue(proxyDisplay), 10) || 0)
            : (parseInt(initialStructured.current || initialStructured.starting || '0', 10) || 0);
          const persistedCurrent = String(initialStructured.current ?? initialStructured.starting ?? '').trim();
          state[key] = persistedCurrent !== ''
            ? (parseInt(persistedCurrent, 10) || 0)
            : (Object.prototype.hasOwnProperty.call(savedState, key)
              ? (parseInt(savedState[key], 10) || 0)
              : proxyInitial);
        });
        try {
          window.localStorage.setItem(storageKey, JSON.stringify(state));
        } catch (error) {}
        const clampValue = function (key, value) {
          const node = statNodeMap[key] || null;
          const minValue = parseInt(node && node.getAttribute('data-min') || '0', 10);
          const maxAttr = node ? node.getAttribute('data-max') : null;
          let maxValue = maxAttr !== null && maxAttr !== '' ? parseInt(maxAttr, 10) : null;
          if ((maxValue === null || Number.isNaN(maxValue)) && key === 'strain') {
            maxValue = 4;
          }
          let next = Math.max(Number.isNaN(minValue) ? 0 : minValue, value);
          if (maxValue !== null && !Number.isNaN(maxValue)) {
            next = Math.min(maxValue, next);
          }
          return next;
        };
        const insertSanitizedEditableText = function (node, value, sanitizer) {
          const nextText = typeof sanitizer === 'function' ? sanitizer(value) : String(value == null ? '' : value);
          if (node && 'setRangeText' in node) {
            try {
              const start = typeof node.selectionStart === 'number' ? node.selectionStart : String(node.value || '').length;
              const end = typeof node.selectionEnd === 'number' ? node.selectionEnd : start;
              node.setRangeText(nextText, start, end, 'end');
              return;
            } catch (error) {
              node.value = nextText;
              return;
            }
          }
          try {
            if (document.queryCommandSupported && document.queryCommandSupported('insertText')) {
              document.execCommand('insertText', false, nextText);
              return;
            }
          } catch (error) {}
          const selection = window.getSelection();
          if (!selection || !selection.rangeCount) {
            writeEditableNodeValue(node, nextText);
            return;
          }
          const range = selection.getRangeAt(0);
          range.deleteContents();
          const textNode = document.createTextNode(nextText);
          range.insertNode(textNode);
          range.setStartAfter(textNode);
          range.collapse(true);
          selection.removeAllRanges();
          selection.addRange(range);
        };
        const sanitizeNumericEditableText = function (value) {
          return String(value == null ? '' : value).replace(/[\r\n]+/g, '').replace(/[^0-9-]/g, '');
        };
        const sanitizeSignedNumericEditableText = function (value) {
          let nextText = String(value == null ? '' : value).replace(/[\r\n]+/g, '').replace(/[^0-9+-]/g, '');
          nextText = nextText.replace(/(?!^)[+-]/g, '');
          if (nextText.length > 1 && (nextText[0] === '+' || nextText[0] === '-')) {
            nextText = nextText[0] + nextText.slice(1).replace(/[+-]/g, '');
          } else {
            nextText = nextText.replace(/[+-]/g, '');
          }
          return nextText;
        };
        const collapseEditableSelectionToEnd = function (node) {
          try {
            const selection = window.getSelection();
            if (!selection) {
              return;
            }
            const range = document.createRange();
            range.selectNodeContents(node);
            range.collapse(false);
            selection.removeAllRanges();
            selection.addRange(range);
          } catch (error) {}
        };
        const sanitizeNumericEditableNode = function (node) {
          const nextText = sanitizeNumericEditableText(readEditableNodeValue(node));
          if ('value' in node) {
            if (String(node.value || '') !== nextText) {
              node.value = nextText;
            }
            return nextText;
          }
          if (String(node.textContent || '') !== nextText || (node.childNodes && node.childNodes.length > 1)) {
            node.textContent = nextText;
            collapseEditableSelectionToEnd(node);
          }
          return nextText;
        };
        const sanitizeSignedNumericEditableNode = function (node) {
          const nextText = sanitizeSignedNumericEditableText(readEditableNodeValue(node));
          if ('value' in node) {
            if (String(node.value || '') !== nextText) {
              node.value = nextText;
            }
            return nextText;
          }
          if (String(node.textContent || '') !== nextText || (node.childNodes && node.childNodes.length > 1)) {
            node.textContent = nextText;
            collapseEditableSelectionToEnd(node);
          }
          return nextText;
        };
        const resolveSingleLineEditableTarget = function (target) {
          if (!target || typeof target.closest !== 'function') {
            return null;
          }
          const node = target.closest('[data-inline-field-edit], [data-structured-current-edit], [data-structured-proxy-edit]');
          if (!node || node.hasAttribute('data-ability-text-edit')) {
            return null;
          }
          return node;
        };
        const sanitizeSingleLineEditorNode = function (node) {
          if (!node) {
            return '';
          }
          if (node.hasAttribute('data-inline-field-edit')) {
            return sanitizeSingleLineEditableNode(node);
          }
          return sanitizeNumericEditableNode(node);
        };
        const saveState = function (options) {
          const config = options && typeof options === 'object' ? options : {};
          try {
            window.localStorage.setItem(storageKey, JSON.stringify(state));
          } catch (error) {}
          scheduleDossierStatePersist(characterName, 'structured', cloneValue(state), {
            manage: manageMode,
            delay: config.immediate ? 0 : 220,
            immediate: !!config.immediate
          });
        };
        if (shell.dataset.singleLineGuardBound !== 'true') {
          shell.dataset.singleLineGuardBound = 'true';
          shell.addEventListener('keydown', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            if (event.key === 'Enter') {
              event.preventDefault();
              event.stopPropagation();
              if (typeof event.stopImmediatePropagation === 'function') {
                event.stopImmediatePropagation();
              }
              sanitizeSingleLineEditorNode(node);
              node.blur();
            }
          }, true);
          shell.addEventListener('keypress', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            if (event.key === 'Enter') {
              event.preventDefault();
              event.stopPropagation();
              if (typeof event.stopImmediatePropagation === 'function') {
                event.stopImmediatePropagation();
              }
            }
          }, true);
          shell.addEventListener('beforeinput', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') {
              event.preventDefault();
              event.stopPropagation();
              if (typeof event.stopImmediatePropagation === 'function') {
                event.stopImmediatePropagation();
              }
            }
          }, true);
          shell.addEventListener('paste', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            event.preventDefault();
            event.stopPropagation();
            const clipboard = event.clipboardData || window.clipboardData;
            const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
            insertSingleLineText(node, pastedText);
            sanitizeSingleLineEditorNode(node);
          }, true);
          shell.addEventListener('drop', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            event.preventDefault();
            event.stopPropagation();
            sanitizeSingleLineEditorNode(node);
          }, true);
          shell.addEventListener('input', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            sanitizeSingleLineEditorNode(node);
          }, true);
          shell.addEventListener('focusout', function (event) {
            const node = resolveSingleLineEditableTarget(event.target);
            if (!node) {
              return;
            }
            sanitizeSingleLineEditorNode(node);
          }, true);
        }
        const healthSegmentWidths = function (currentValue, maxValue, strainValue, totalSegments) {
          const total = Math.max(1, parseInt(maxValue || '1', 10) || 1);
          const current = Math.max(0, Math.min(total, parseInt(currentValue || '0', 10) || 0));
          const strain = Math.max(0, Math.min(totalSegments, parseInt(strainValue || '0', 10) || 0));
          const enabledSegments = Math.max(0, Math.min(totalSegments, totalSegments - strain));
          const widths = [];
          if (enabledSegments <= 0) {
            for (let index = 0; index < totalSegments; index += 1) {
              widths.push(0);
            }
            return { enabledSegments: enabledSegments, widths: widths };
          }
          for (let index = 0; index < totalSegments; index += 1) {
            if (index >= enabledSegments) {
              widths.push(0);
              continue;
            }
            if (index < enabledSegments - 1) {
              widths.push(1);
              continue;
            }
            widths.push(Math.max(0, Math.min(1, current / total)));
          }
          return { enabledSegments: enabledSegments, widths: widths };
        };
        const readCharacterEditorState = function () {
          let savedEditorState = {};
          if (characterScope && typeof characterScope.__getCharacterEditorState === 'function') {
            try {
              savedEditorState = characterScope.__getCharacterEditorState() || {};
            } catch (error) {
              savedEditorState = {};
            }
          }
          if (!savedEditorState || typeof savedEditorState !== 'object' || !Object.keys(savedEditorState).length) {
            try {
              const raw = window.localStorage.getItem(editorStorageKey);
              savedEditorState = raw ? JSON.parse(raw) || {} : {};
            } catch (error) {
              savedEditorState = {};
            }
          }
          return {
            techniques: Array.isArray(savedEditorState.techniques) ? savedEditorState.techniques : (Array.isArray(initialEditorState.techniques) ? initialEditorState.techniques : []),
            attributes: Object.assign({}, savedEditorState.attributes || {}, initialEditorState.attributes || {}),
            tierValue: Math.max(1, parseInt((initialEditorState.tier_value ?? savedEditorState.tier_value ?? 1), 10) || 1),
          };
        };
        const editorTechniqueOwned = function (rows, targetKey) {
          const normalizedTarget = String(targetKey || '').trim().toLowerCase();
          return (Array.isArray(rows) ? rows : []).some(function (entry) {
            const name = String(entry && entry.name || '').trim().toLowerCase();
            return name && name.replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') === normalizedTarget && normalizeTechniqueLevel(entry && entry.level || 0) > 0;
          });
        };
        const activeStatusSet = function () {
          const active = new Set();
          characterScope.querySelectorAll('.status-row input[type="checkbox"]:checked').forEach(function (checkbox) {
            const row = checkbox.closest('.status-row');
            const labelNode = row ? row.querySelector('.status-label') : null;
            const label = String(labelNode ? labelNode.textContent || '' : '').trim().toLowerCase();
            if (label) {
              active.add(label);
            }
          });
          return active;
        };
        const resourceCatalog = initialEditorState && typeof initialEditorState.resource_catalog === 'object' && initialEditorState.resource_catalog
          ? initialEditorState.resource_catalog
          : {};
        const normalizeTechniqueKey = function (value) {
          return String(value == null ? '' : value)
            .trim()
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, '_')
            .replace(/^_+|_+$/g, '');
        };
        const normalizeTechniqueLevelLocal = function (value) {
          return Math.max(0, Math.min(3, parseInt(value || '0', 10) || 0));
        };
        const parseTechniqueResourceConfiguredValue = function (raw, attributes) {
          const text = String(raw || '').trim();
          if (!text) {
            return null;
          }
          if (/^-?\d+$/.test(text)) {
            return parseInt(text, 10) || 0;
          }
          const attr = attributes || {};
          const body = Math.max(0, parseInt(attr.body || '0', 10) || 0);
          const talent = Math.max(0, parseInt(attr.talent || '0', 10) || 0);
          const spirit = Math.max(0, parseInt(attr.spirit || '0', 10) || 0);
          const mind = Math.max(0, parseInt(attr.mind || '0', 10) || 0);
          switch (text.toLowerCase()) {
            case 'body':
              return body;
            case 'talent':
              return talent;
            case 'spirit':
              return spirit;
            case 'mind':
              return mind;
            case 'half_body':
              return Math.ceil(body / 2);
            case 'half_talent':
              return Math.ceil(talent / 2);
            case 'half_spirit':
              return Math.ceil(spirit / 2);
            case 'half_mind':
              return Math.ceil(mind / 2);
            case '2_plus_half_body':
              return 2 + Math.ceil(body / 2);
            case '2_plus_half_talent':
              return 2 + Math.ceil(talent / 2);
            case '2_plus_half_spirit':
              return 2 + Math.ceil(spirit / 2);
            case '2_plus_half_mind':
              return 2 + Math.ceil(mind / 2);
            default:
              return null;
          }
        };
        const shouldDisplayTechniqueResourceMaximum = function (startingValue, maximumValue, payload) {
          const info = payload && typeof payload === 'object' ? payload : {};
          const trackerStyle = String(info.tracker_style || '').trim().toLowerCase();
          if (trackerStyle === 'pool') {
            return false;
          }
          if (info.always_show_max) {
            return maximumValue != null;
          }
          if (trackerStyle === 'clock') {
            return maximumValue != null;
          }
          if (maximumValue == null) {
            return false;
          }
          if (startingValue == null) {
            return true;
          }
          return Number(maximumValue) !== Number(startingValue);
        };
        const techniqueResourceProfile = function (name, level, attributes) {
          const techniqueKey = normalizeTechniqueKey(name || '');
          const normalizedLevel = normalizeTechniqueLevelLocal(level || 0);
          const entries = Array.isArray(resourceCatalog[techniqueKey]) ? resourceCatalog[techniqueKey] : [];
          const resourceEntries = entries.filter(function (entry) {
            const minimumLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
            return minimumLevel <= normalizedLevel;
          });
          if (!resourceEntries.length) {
            return null;
          }
          const directEntry = resourceEntries.reduce(function (selected, entry) {
            const resourceType = String(entry && entry.resource_type || '').trim().toLowerCase();
            const replaces = String(entry && entry.replaces_resource_key || '').trim().toLowerCase();
            const scope = String(entry && entry.scope || '').trim().toLowerCase();
            const payload = entry && typeof entry.payload === 'object' ? entry.payload : {};
            const isRelevant = resourceType === 'alt_resource'
              || !!replaces
              || scope.indexOf('transform') >= 0
              || !!payload.transformation_only;
            if (!isRelevant) {
              return selected;
            }
            if (!selected) {
              return entry;
            }
            const selectedLevel = Math.max(1, parseInt(selected && selected.level || '1', 10) || 1);
            const entryLevel = Math.max(1, parseInt(entry && entry.level || '1', 10) || 1);
            return entryLevel >= selectedLevel ? entry : selected;
          }, null);
          if (!directEntry) {
            return null;
          }
          const replaces = String(directEntry.replaces_resource_key || '').trim().toLowerCase();
          const scope = String(directEntry.scope || '').trim().toLowerCase();
          const payload = directEntry && typeof directEntry.payload === 'object' ? directEntry.payload : {};
          const startingValue = parseTechniqueResourceConfiguredValue(directEntry.starting_value_formula || directEntry.starting_value || '', attributes);
          const configuredMaximum = parseTechniqueResourceConfiguredValue(directEntry.maximum_value_formula || directEntry.maximum_value || '', attributes);
          const isAlt = String(directEntry.resource_type || '').trim().toLowerCase() === 'alt_resource';
          return {
            techniqueName: String(name || '').trim(),
            resourceName: String(directEntry.display_name || '').trim(),
            startingValue: startingValue,
            maximumValue: shouldDisplayTechniqueResourceMaximum(startingValue, configuredMaximum, payload)
              ? configuredMaximum
              : null,
            replacesResourceKey: replaces,
            isAltResource: isAlt || !!replaces,
            isTransformation: scope.indexOf('transform') >= 0 || !!payload.transformation_only || replaces === 'focus_health_overlay',
            scope: scope,
          };
        };
        const activeTechniqueResourceProfiles = function (techniques, attributes) {
          return (Array.isArray(techniques) ? techniques : []).map(function (entry) {
            const name = String(entry && entry.name || '').trim();
            const level = normalizeTechniqueLevelLocal(entry && entry.level || 0);
            if (!name || level <= 0) {
              return null;
            }
            return techniqueResourceProfile(name, level, attributes);
          }).filter(Boolean);
        };
        const activeAltFocusProfiles = function (techniques, attributes) {
          return activeTechniqueResourceProfiles(techniques, attributes).filter(function (profile) {
            return !!profile && String(profile.replacesResourceKey || '').indexOf('focus') >= 0;
          });
        };
        const techniqueDrivenFocusPresentation = function (techniques, attributes, structuredState) {
          const sourceAttributes = attributes && typeof attributes === 'object' ? attributes : {};
          const sourceStructured = structuredState && typeof structuredState === 'object' ? structuredState : {};
          const spiritValue = Math.max(0, parseInt(sourceAttributes.spirit || '0', 10) || 0);
          const mindValue = Math.max(0, parseInt(sourceAttributes.mind || '0', 10) || 0);
          let spellcrafterBonus = 0;
          let autophageActive = false;
          (Array.isArray(techniques) ? techniques : []).forEach(function (entry) {
            const name = String(entry && entry.name || '').trim().toLowerCase();
            const level = Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0));
            if (!name || level <= 0) {
              return;
            }
            if (name === 'spellcrafter' && level >= 2) {
              spellcrafterBonus += mindValue;
            }
            if (name === 'autophage') {
              autophageActive = true;
            }
          });
          const baseFocusFloor = 1 + Math.ceil(spiritValue / 2);
          const baseStarting = Math.max(
            0,
            parseInt(
              String(
                sourceStructured.starting != null && String(sourceStructured.starting).trim() !== ''
                  ? sourceStructured.starting
                  : (sourceStructured.maximum != null && String(sourceStructured.maximum).trim() !== ''
                    ? sourceStructured.maximum
                    : 0)
              ),
              10
            ) || 0
          );
          const profiles = activeAltFocusProfiles(techniques, sourceAttributes);
          const profile = profiles.length === 1 ? profiles[0] : null;
          let startingValue = profile && profile.startingValue != null
            ? Math.max(0, parseInt(profile.startingValue || '0', 10) || 0)
            : baseStarting;
          let maximumValue = profile && profile.maximumValue != null
            ? Math.max(0, parseInt(profile.maximumValue || '0', 10) || 0)
            : null;
          if (spellcrafterBonus > 0) {
            startingValue += spellcrafterBonus;
          }
          if (!profile && autophageActive) {
            maximumValue = null;
            startingValue = baseFocusFloor;
          }
          return {
            label: profile && profile.resourceName ? profile.resourceName : 'Focus',
            starting: Math.max(0, startingValue),
            maximum: maximumValue,
            hidden: autophageActive,
            profile: profile,
            spellcrafterBonus: spellcrafterBonus,
          };
        };
        const deriveTechniqueStructuredModifiers = function () {
          const editorState = readCharacterEditorState();
          const attributes = editorState.attributes || {};
          const bodyValue = Math.max(0, parseInt(attributes.body || '0', 10) || 0);
          const spiritValue = Math.max(0, parseInt(attributes.spirit || '0', 10) || 0);
          const baseFocusFloor = 1 + Math.ceil(spiritValue / 2);
          const focusNode = statNodeMap.focus || null;
          const rawFocusBase = focusNode
            ? (parseInt(focusNode.getAttribute('data-base') || focusNode.getAttribute('data-max') || '0', 10) || 0)
            : 0;
          const modifiers = {
            healthMaxBonus: 0,
            armorBaseBonus: 0,
            speedMin: null,
            focusMaxOverride: null,
            focusStartingBonus: 0,
            focusStartingDetails: [],
            resourceProfile: null,
          };
          const focusPresentation = techniqueDrivenFocusPresentation(
            editorState.techniques,
            attributes,
            editorState.structured && editorState.structured.focus ? editorState.structured.focus : {}
          );
          modifiers.resourceProfile = focusPresentation.profile || null;
          modifiers.focusStartingBonus = Math.max(0, parseInt(focusPresentation.spellcrafterBonus || '0', 10) || 0);
          if (modifiers.focusStartingBonus > 0) {
            modifiers.focusStartingDetails.push('Spellcrafter II = Starting Focus increases by [MIND] (' + String(modifiers.focusStartingBonus) + ').');
          }
          let autophageActive = false;
          (Array.isArray(editorState.techniques) ? editorState.techniques : []).forEach(function (entry) {
            const name = String(entry && entry.name || '').trim().toLowerCase();
            const level = Math.max(0, Math.min(3, parseInt(entry && entry.level || '0', 10) || 0));
            if (!name || level <= 0) {
              return;
            }
            if (name === 'iron bodied') {
              if (level >= 1) {
                modifiers.speedMin = Math.max(modifiers.speedMin || 0, 3);
              }
              if (level >= 2) {
                modifiers.armorBaseBonus += Math.ceil(bodyValue / 2);
              }
            }
            if (name === 'autophage') {
              autophageActive = true;
            }
          });
          if (autophageActive) {
            modifiers.healthMaxBonus += Math.max(0, (rawFocusBase + modifiers.focusStartingBonus) - baseFocusFloor);
            modifiers.focusMaxOverride = baseFocusFloor;
          }
          return modifiers;
        };
        const applyDerivedStatusSpeed = function (rawSpeed, minimumSpeed) {
          const active = activeStatusSet();
          let currentSpeed = Math.max(0, parseInt(rawSpeed || '0', 10) || 0);
          if (active.has('immobilized') || active.has('snared')) {
            currentSpeed = 0;
          } else {
            if (active.has('slowed')) {
              currentSpeed *= 0.5;
            }
            if (active.has('hastened')) {
              currentSpeed *= 2;
            }
            currentSpeed = Math.round(currentSpeed);
          }
          if (minimumSpeed != null) {
            currentSpeed = Math.max(minimumSpeed, currentSpeed);
          }
          return currentSpeed;
        };
        const currentSpeedStatusSymbol = function () {
          const active = activeStatusSet();
          if (active.has('immobilized') || active.has('snared')) {
            return '⏸';
          }
          const slowed = active.has('slowed');
          const hastened = active.has('hastened');
          if (slowed && hastened) {
            return '';
          }
          if (hastened) {
            return '+';
          }
          if (slowed) {
            return '−';
          }
          return '';
        };
        const formatSignedModifier = function (value) {
          const parsed = parseInt(value || '0', 10) || 0;
          return parsed >= 0 ? '+' + String(parsed) : String(parsed);
        };
        const readStructuredModifier = function (key) {
          const node = statNodeMap[key] || null;
          if (!node) {
            return 0;
          }
          return parseInt(node.getAttribute('data-modifier') || '0', 10) || 0;
        };
        const setStructuredMetricValue = function (displayNode, valueText, helperText) {
          if (!displayNode) {
            return;
          }
          const text = String(valueText == null ? '' : valueText);
          if (!helperText) {
            displayNode.textContent = text;
            return;
          }
          displayNode.innerHTML = escapeHtml(text) + '<span class="structured-bonus-indicator tooltip-anchor">+<span class="tooltip-popout">' + escapeHtml(String(helperText || '').trim()) + '</span></span>';
        };
        const updateHealthTrack = function () {
          const healthNode = statNodeMap.health || null;
          const healthCurrentDisplay = healthNode ? healthNode.querySelector('[data-structured-current-display]') : null;
          const healthTrack = shell.querySelector('[data-health-track]');
          const derived = deriveTechniqueStructuredModifiers();
          const rawHealthMax = parseInt(healthNode && healthNode.getAttribute('data-max') || '1', 10) || 1;
          const healthMax = Math.max(1, rawHealthMax + (parseInt(derived.healthMaxBonus || '0', 10) || 0));
          const healthCurrent = Math.max(0, Math.min(healthMax, parseInt(state.health || 0, 10) || 0));
          const strainCurrent = Math.max(0, Math.min(4, parseInt(state.strain || 0, 10) || 0));
          state.health = healthCurrent;
          state.strain = strainCurrent;
          if (healthCurrentDisplay) {
            writeEditableNodeValue(healthCurrentDisplay, String(healthCurrent));
          }
          const healthMaxDisplay = healthNode ? healthNode.querySelector('[data-health-max-display]') : null;
          if (healthMaxDisplay) {
            healthMaxDisplay.textContent = String(healthMax);
          }
          if (!healthTrack) {
            return;
          }
          const segmentState = healthSegmentWidths(healthCurrent, healthMax, strainCurrent, 4);
          const enabledSegments = segmentState.enabledSegments;
          Array.from(healthTrack.querySelectorAll('.health-segment')).forEach(function (segment, index) {
            const fill = segment.querySelector('.health-segment-fill');
            const disabled = index >= enabledSegments;
            const width = Math.max(0, Math.min(1, segmentState.widths[index] || 0));
            segment.classList.toggle('disabled', disabled);
            segment.classList.toggle('is-empty', !disabled && width <= 0.001);
            if (!fill) {
              return;
            }
            if (disabled) {
              fill.style.width = '0%';
              return;
            }
            fill.style.width = (width * 100).toFixed(2) + '%';
          });
        };
        const updateProxyDisplays = function () {
          proxyNodes.forEach(function (node) {
            const key = String(node.getAttribute('data-structured-proxy') || '').trim();
            if (!key || !Object.prototype.hasOwnProperty.call(state, key)) {
              return;
            }
            const display = node.querySelector('[data-structured-proxy-display]');
            if (display) {
              writeEditableNodeValue(display, String(clampValue(key, parseInt(state[key] || 0, 10) || 0)));
            }
          });
        };
        const ensureStructuredMetric = function (node, kind, labelText) {
          if (!node) {
            return null;
          }
          const metrics = node.querySelector('.structured-stat-metrics');
          if (!metrics) {
            return null;
          }
          const attr = kind === 'starting' ? 'data-structured-starting-display' : 'data-structured-max-display';
          let metric = metrics.querySelector('[' + attr + ']');
          if (!metric) {
            metric = document.createElement('div');
            metric.className = 'structured-stat-metric';
            metric.innerHTML = '<span class="metric-value" ' + attr + '></span><span class="metric-key"></span>';
            metrics.appendChild(metric);
          }
          const keyNode = metric.parentElement ? metric.parentElement.querySelector('.metric-key') : null;
          if (keyNode) {
            keyNode.textContent = labelText;
          }
          return metric;
        };
        const applyFocusResourcePresentation = function (derived) {
          const focusNode = statNodeMap.focus || null;
          if (!focusNode) {
            return;
          }
          const editorState = readCharacterEditorState();
          const autophageActive = editorTechniqueOwned(editorState.techniques, 'autophage');
          focusNode.hidden = autophageActive;
          focusNode.classList.toggle('is-hidden-technique-resource', autophageActive);
          if (autophageActive) {
            return;
          }
          const labelNode = focusNode.querySelector('.label');
          const profile = derived && derived.resourceProfile ? derived.resourceProfile : null;
          const focusStartingBonus = Math.max(0, parseInt(derived && derived.focusStartingBonus || '0', 10) || 0);
          const rawBase = parseInt(focusNode.getAttribute('data-base') || '0', 10) || 0;
          const modifierValue = readStructuredModifier('focus');
          const rawMax = focusNode.getAttribute('data-max') !== null && focusNode.getAttribute('data-max') !== ''
            ? (parseInt(focusNode.getAttribute('data-max') || '0', 10) || 0)
            : null;
          const focusBonusDetails = Array.isArray(derived && derived.focusStartingDetails) ? derived.focusStartingDetails.filter(Boolean) : [];
          const focusBonusHelper = focusBonusDetails.join('\n');
          const startingValue = (profile && profile.startingValue != null
            ? Math.max(0, parseInt(profile.startingValue || '0', 10) || 0)
            : Math.max(0, parseInt((derived.focusMaxOverride != null ? derived.focusMaxOverride : (rawBase || rawMax || 0)) || '0', 10) || 0))
            + focusStartingBonus
            + modifierValue;
          const maximumValue = profile && profile.maximumValue != null
            ? Math.max(0, parseInt(profile.maximumValue || '0', 10) || 0) + modifierValue
            : null;
          if (labelNode) {
            labelNode.textContent = profile && profile.resourceName ? profile.resourceName : 'Focus';
          }
          const currentDisplay = focusNode.querySelector('[data-structured-current-display]');
          if (currentDisplay) {
            currentDisplay.setAttribute('data-structured-current-edit', 'focus');
            currentDisplay.setAttribute('aria-label', (profile && profile.resourceName ? profile.resourceName : 'Focus') + ' Current');
          }
          const startingMetric = ensureStructuredMetric(focusNode, 'starting', 'Starting');
          const startingDisplay = startingMetric ? startingMetric.parentElement.querySelector('[data-structured-starting-display]') : null;
          if (startingDisplay) {
            setStructuredMetricValue(startingDisplay, String(startingValue), focusBonusHelper);
          }
          const maxMetric = maximumValue != null ? ensureStructuredMetric(focusNode, 'maximum', 'Max') : focusNode.querySelector('[data-structured-max-display]');
          if (maximumValue != null && maxMetric) {
            setStructuredMetricValue(maxMetric, String(maximumValue), '');
          }
          if (maximumValue == null) {
            const existingMax = focusNode.querySelector('[data-structured-max-display]');
            const metricNode = existingMax ? existingMax.closest('.structured-stat-metric') : null;
            if (metricNode) {
              metricNode.remove();
            }
          }
        };
        const updateDisplays = function (options) {
          const derived = deriveTechniqueStructuredModifiers();
          applyFocusResourcePresentation(derived);
          statNodes.forEach(function (node) {
            const key = String(node.getAttribute('data-structured-stat') || '').trim();
            if (!key || key === 'health') {
              return;
            }
            const display = node.querySelector('[data-structured-current-display]');
            const startingDisplay = node.querySelector('[data-structured-starting-display]');
            const maxDisplay = node.querySelector('[data-structured-max-display]');
            const modifierDisplay = node.querySelector('[data-structured-modifier-display]');
            const rawBase = parseInt(node.getAttribute('data-base') || '0', 10) || 0;
            const modifierValue = readStructuredModifier(key);
            const rawMax = node.getAttribute('data-max') !== null && node.getAttribute('data-max') !== ''
              ? (parseInt(node.getAttribute('data-max') || '0', 10) || 0)
              : null;
            if (modifierDisplay) {
              writeEditableNodeValue(modifierDisplay, formatSignedModifier(modifierValue));
            }
            if (key === 'armor' && startingDisplay) {
              setStructuredMetricValue(startingDisplay, String(rawBase + (parseInt(derived.armorBaseBonus || '0', 10) || 0) + modifierValue), '');
            }
            if (key === 'focus') {
              const focusProfile = derived.resourceProfile || null;
              const focusMax = focusProfile && focusProfile.maximumValue != null
                ? Math.max(0, parseInt(focusProfile.maximumValue || '0', 10) || 0) + modifierValue
                : (derived.focusMaxOverride != null
                  ? Math.max(0, parseInt(derived.focusMaxOverride || '0', 10) || 0)
                  : Math.max(0, parseInt((rawMax != null ? rawMax : rawBase) || '0', 10) || 0));
              if (startingDisplay) {
                const nextStarting = (focusProfile && focusProfile.startingValue != null
                  ? Math.max(0, parseInt(focusProfile.startingValue || '0', 10) || 0)
                  : focusMax) + Math.max(0, parseInt(derived.focusStartingBonus || '0', 10) || 0) + modifierValue;
                const focusBonusDetails = Array.isArray(derived.focusStartingDetails) ? derived.focusStartingDetails.filter(Boolean) : [];
                  setStructuredMetricValue(startingDisplay, String(nextStarting), focusBonusDetails.join('\n'));
              }
              if (maxDisplay && (focusProfile && focusProfile.maximumValue != null)) {
                setStructuredMetricValue(maxDisplay, String(focusMax), '');
              }
            } else {
              if (startingDisplay) {
                setStructuredMetricValue(startingDisplay, String(rawBase + modifierValue), '');
              }
              if (maxDisplay && rawMax != null) {
                setStructuredMetricValue(maxDisplay, String(rawMax + modifierValue), '');
              }
            }
            if (display) {
              let nextValue = clampValue(key, parseInt(state[key] || 0, 10) || 0);
              if (key === 'speed') {
                nextValue = applyDerivedStatusSpeed(nextValue, derived.speedMin);
              } else if (key === 'focus') {
                const focusProfile = derived.resourceProfile || null;
                if (focusProfile && focusProfile.maximumValue != null) {
                  nextValue = Math.max(0, Math.min((parseInt(focusProfile.maximumValue || '0', 10) || 0) + modifierValue, nextValue));
                } else if (derived.focusMaxOverride != null) {
                  nextValue = Math.max(0, Math.min((parseInt(derived.focusMaxOverride || '0', 10) || 0) + modifierValue, nextValue));
                }
              }
              writeEditableNodeValue(display, String(nextValue));
              if (key === 'speed') {
                const host = display.parentElement;
                if (host) {
                  let symbolNode = host.querySelector('[data-speed-status-symbol]');
                  if (!symbolNode) {
                    symbolNode = document.createElement('span');
                    symbolNode.className = 'structured-speed-symbol';
                    symbolNode.setAttribute('data-speed-status-symbol', '1');
                    host.appendChild(symbolNode);
                  }
                  const symbol = currentSpeedStatusSymbol();
                  symbolNode.textContent = symbol;
                  symbolNode.hidden = !symbol;
                }
              }
            }
          });
          updateProxyDisplays();
          updateHealthTrack();
          saveState(options);
        };
        const editableNodes = Array.from(shell.querySelectorAll('[data-structured-current-edit]'));
        editableNodes.forEach(function (node) {
          if (node.dataset.structuredEditBound === 'true') {
            return;
          }
          node.dataset.structuredEditBound = 'true';
          node.addEventListener('focus', function () {
            node.dataset.previousValue = sanitizeNumericEditableNode(node);
            const parent = node.parentElement;
            if (parent) {
              parent.classList.add('is-editing');
            }
            try {
              if (typeof node.select === 'function') {
                node.select();
              } else {
                const selection = window.getSelection();
                const range = document.createRange();
                range.selectNodeContents(node);
                selection.removeAllRanges();
                selection.addRange(range);
              }
            } catch (error) {}
          });
          node.addEventListener('keydown', function (event) {
            if (event.key === 'Enter') {
              event.preventDefault();
              node.blur();
              return;
            }
            if (event.key === 'Escape') {
              event.preventDefault();
              writeEditableNodeValue(node, node.dataset.previousValue || readEditableNodeValue(node));
              node.blur();
              return;
            }
          });
          node.addEventListener('keypress', function (event) {
            if (event.key === 'Enter') {
              event.preventDefault();
            }
          });
          node.addEventListener('beforeinput', function (event) {
            if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') {
              event.preventDefault();
            }
          });
          node.addEventListener('paste', function (event) {
            event.preventDefault();
              const clipboard = event.clipboardData || window.clipboardData;
              const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
              insertSanitizedEditableText(node, pastedText, sanitizeNumericEditableText);
            });
          node.addEventListener('drop', function (event) {
            event.preventDefault();
          });
          node.addEventListener('input', function () {
            sanitizeNumericEditableNode(node);
            const key = String(node.getAttribute('data-structured-current-edit') || '').trim();
            if (key === 'health' || key === 'strain') {
              const typed = parseInt(readEditableNodeValue(node).trim(), 10);
              if (!Number.isNaN(typed)) {
                state[key] = clampValue(key, typed);
                updateDisplays({ immediate: true });
              }
            }
          });
          node.addEventListener('blur', function () {
            const key = String(node.getAttribute('data-structured-current-edit') || '').trim();
            const previous = parseInt(node.dataset.previousValue || '0', 10) || 0;
            const typed = parseInt(sanitizeNumericEditableNode(node), 10);
            const next = Number.isNaN(typed) ? previous : typed;
            if (key) {
              state[key] = clampValue(key, next);
            }
            const parent = node.parentElement;
            if (parent) {
              parent.classList.remove('is-editing');
            }
            updateDisplays({ immediate: true });
          });
        });
        statNodes.forEach(function (node) {
          const key = String(node.getAttribute('data-structured-stat') || '').trim();
          if (!key) {
            return;
          }
          node.querySelectorAll('[data-structured-adjust]').forEach(function (button) {
            button.addEventListener('click', function () {
              const delta = parseInt(button.getAttribute('data-structured-adjust') || '0', 10) || 0;
              state[key] = clampValue(key, (parseInt(state[key] || 0, 10) || 0) + delta);
              updateDisplays({ immediate: true });
            });
          });
        });
        proxyNodes.forEach(function (node) {
          const key = String(node.getAttribute('data-structured-proxy') || '').trim();
          if (!key) {
            return;
          }
          const editable = node.querySelector('[data-structured-proxy-edit]');
          if (editable && editable.dataset.structuredProxyBound !== 'true') {
            editable.dataset.structuredProxyBound = 'true';
            editable.addEventListener('focus', function () {
              editable.dataset.previousValue = String(clampValue(key, parseInt(state[key] || 0, 10) || 0));
              editable.classList.add('is-editing');
              try {
                if (typeof editable.select === 'function') {
                  editable.select();
                } else {
                  const selection = window.getSelection();
                  const range = document.createRange();
                  range.selectNodeContents(editable);
                  selection.removeAllRanges();
                  selection.addRange(range);
                }
              } catch (error) {}
            });
            editable.addEventListener('keydown', function (event) {
              if (event.key === 'Enter') {
                event.preventDefault();
                editable.blur();
                return;
              }
              if (event.key === 'Escape') {
                event.preventDefault();
                writeEditableNodeValue(editable, editable.dataset.previousValue || readEditableNodeValue(editable));
                editable.blur();
              }
            });
            editable.addEventListener('keypress', function (event) {
              if (event.key === 'Enter') {
                event.preventDefault();
              }
            });
            editable.addEventListener('beforeinput', function (event) {
              if (event.inputType === 'insertParagraph' || event.inputType === 'insertLineBreak') {
                event.preventDefault();
              }
            });
            editable.addEventListener('paste', function (event) {
              event.preventDefault();
              const clipboard = event.clipboardData || window.clipboardData;
              const pastedText = clipboard ? (clipboard.getData('text/plain') || '') : '';
              insertSanitizedEditableText(editable, pastedText, sanitizeNumericEditableText);
            });
            editable.addEventListener('drop', function (event) {
              event.preventDefault();
            });
            editable.addEventListener('input', function () {
              sanitizeNumericEditableNode(editable);
              const typed = parseInt(readEditableNodeValue(editable).trim(), 10);
              if (!Number.isNaN(typed)) {
                state[key] = clampValue(key, typed);
                updateDisplays({ immediate: true });
              }
            });
            editable.addEventListener('blur', function () {
              const previous = parseInt(editable.dataset.previousValue || '0', 10) || 0;
              const typed = parseInt(sanitizeNumericEditableNode(editable), 10);
              const next = Number.isNaN(typed) ? previous : typed;
              state[key] = clampValue(key, next);
              editable.classList.remove('is-editing');
              updateDisplays({ immediate: true });
            });
          }
        });
        shell.__refreshStructuredDisplays = updateDisplays;
        updateDisplays();
      };
      const initOnboardShell = function (shell) {
        if (!shell || shell.dataset.onboardBound === 'true') {
          return;
        }
        shell.dataset.onboardBound = 'true';
        const escapeHtml = function (value) {
          return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
        };
        const parseJsonNode = function (selector, fallback) {
          const node = shell.querySelector(selector);
          if (!node) {
            return fallback;
          }
          try {
            return JSON.parse(node.textContent || '') || fallback;
          } catch (error) {
            return fallback;
          }
        };
        const boonCatalog = parseJsonNode('[data-onboard-boon-data]', {});
        const techniqueRows = parseJsonNode('[data-onboard-tech-data]', []);
        const initialState = parseJsonNode('[data-onboard-state]', {});
        const techniqueMap = {};
        techniqueRows.forEach(function (entry) {
          const name = String(entry && entry.name || '').trim();
          if (name) {
            techniqueMap[name] = entry;
          }
        });

        const outlookSelect = shell.querySelector('[data-onboard-outlook-select]');
        const boonGrid = shell.querySelector('[data-onboard-boon-options]');
        const boonCount = shell.querySelector('[data-onboard-boon-count]');
        const bonusTotalNode = shell.querySelector('[data-rank-bonus-total]');
        const bonusAbilityNode = shell.querySelector('[data-rank-bonus-ability]');
        const abilityMinimumNode = shell.querySelector('[data-ability-minimum]');
        const abilityRankTotalNode = shell.querySelector('[data-ability-rank-total]');
        const rankCapNode = shell.querySelector('[data-rank-cap-total]');
        const emptyBoonNote = shell.querySelector('.onboard-empty-note');
        const boonSelections = {};
        const abilityWordCountInput = shell.querySelector('[data-ability-word-count]');
        const addAbilityWordButton = shell.querySelector('[data-add-ability-word]');
        const techniqueSlotCountInput = shell.querySelector('[data-technique-slot-count]');
        const addTechniqueRowButton = shell.querySelector('[data-add-technique-row]');
        const initialOutlook = String(initialState.primary_outlook || '').trim();
        const initialBoons = Array.isArray(initialState.boons) ? initialState.boons : [];
        if (initialOutlook && initialBoons.length) {
          boonSelections[initialOutlook] = {};
          initialBoons.forEach(function (name) {
            const normalized = String(name || '').trim();
            if (normalized) {
              boonSelections[initialOutlook][normalized] = true;
            }
          });
        }
        const resolveBoonEntries = function (outlook) {
          const directKey = String(outlook || '').trim();
          if (!directKey) {
            return [];
          }
          const normalizeOutlookKey = function (value) {
            return String(value == null ? '' : value)
              .trim()
              .toLowerCase()
              .replace(/^the\s+/, '')
              .trim();
          };
          if (Array.isArray(boonCatalog[directKey])) {
            return boonCatalog[directKey];
          }
          const normalizedTarget = normalizeOutlookKey(directKey);
          const fallbackKey = Object.keys(boonCatalog).find(function (label) {
            return normalizeOutlookKey(label) === normalizedTarget;
          });
          return fallbackKey && Array.isArray(boonCatalog[fallbackKey]) ? boonCatalog[fallbackKey] : [];
        };
        const selectedBoonEntries = function () {
          const outlook = outlookSelect ? String(outlookSelect.value || '').trim() : '';
          const entries = resolveBoonEntries(outlook);
          const selected = boonSelections[outlook] || {};
          return entries.filter(function (entry) {
            const name = String(entry && entry.name || '').trim();
            return !!selected[name];
          });
        };
        const currentRankBudget = function () {
          const selectedEntries = selectedBoonEntries();
          const abilityWordCosts = Array.from(shell.querySelectorAll('[data-ability-word-cost]'));
          const bonusTotal = selectedEntries.reduce(function (sum, entry) {
            return sum + (parseInt(entry && entry.rank_bonus_total || 0, 10) || 0);
          }, 0);
          const bonusAbility = selectedEntries.reduce(function (sum, entry) {
            return sum + (parseInt(entry && entry.rank_bonus_ability || 0, 10) || 0);
          }, 0);
          const abilitySpent = abilityWordCosts.reduce(function (sum, input) {
            return sum + Math.max(0, parseInt(input.value || '0', 10) || 0);
          }, 0);
          const totalCap = 10 + bonusTotal;
          const abilityMin = 4 + bonusAbility;
          return {
            bonusTotal: bonusTotal,
            bonusAbility: bonusAbility,
            abilitySpent: abilitySpent,
            totalCap: totalCap,
            abilityMin: abilityMin,
            skillCap: Math.max(0, totalCap - abilitySpent),
            remaining: totalCap - abilitySpent,
          };
        };
        const setPillAlert = function (node, isAlert) {
          if (!node) {
            return;
          }
          const pill = node.closest('.onboard-choice-pill');
          if (pill) {
            pill.classList.toggle('is-over', !!isAlert);
          }
        };
        const setNodeText = function (node, value) {
          if (node) {
            node.textContent = String(value);
          }
        };
        const syncRankBudgetReadout = function () {
          const budget = currentRankBudget();
          const skillSpent = Array.from(shell.querySelectorAll('[data-skill-rank-select]')).reduce(function (sum, select) {
            return sum + Math.max(0, Math.min(3, parseInt(select.value || '0', 10) || 0));
          }, 0);
          if (bonusTotalNode) {
            bonusTotalNode.textContent = String(budget.bonusTotal);
          }
          if (bonusAbilityNode) {
            bonusAbilityNode.textContent = String(budget.bonusAbility);
          }
          if (abilityMinimumNode) {
            abilityMinimumNode.textContent = String(budget.abilityMin);
          }
          if (abilityRankTotalNode) {
            abilityRankTotalNode.textContent = String(budget.abilitySpent);
          }
          if (rankCapNode) {
            rankCapNode.textContent = String(budget.totalCap);
          }
          setPillAlert(abilityMinimumNode, budget.abilitySpent < budget.abilityMin);
          setPillAlert(rankCapNode, (budget.abilitySpent + skillSpent) > budget.totalCap);
          return budget;
        };
        const renderBoons = function () {
          if (!outlookSelect || !boonGrid) {
            return;
          }
          const outlook = String(outlookSelect.value || '').trim();
          const entries = resolveBoonEntries(outlook);
          if (!entries.length) {
            boonGrid.innerHTML = '';
            if (emptyBoonNote) {
              emptyBoonNote.textContent = outlook
                ? 'No boon references were available for the selected outlook.'
                : 'Select a primary outlook to preview its available boons.';
            }
            if (boonCount) {
              boonCount.textContent = '0';
            }
            syncRankBudgetReadout();
            return;
          }
          if (!boonSelections[outlook]) {
            boonSelections[outlook] = {};
          }
          boonGrid.innerHTML = entries.map(function (entry, index) {
            const name = String(entry && entry.name || '').trim();
            const desc = String(entry && entry.description || '').trim();
            const checked = boonSelections[outlook][name] ? ' checked' : '';
            return '<label class="onboard-boon-card"><div class="onboard-boon-head"><input type="checkbox" name="boons" value="' + escapeHtml(name) + '" data-onboard-boon-box data-boon-outlook="' + escapeHtml(outlook) + '" data-boon-name="' + escapeHtml(name) + '"' + checked + '><div class="onboard-boon-name">' + escapeHtml(name || ('Boon ' + (index + 1))) + '</div></div><div class="onboard-boon-desc">' + escapeHtml(desc || 'No boon description was available.') + '</div></label>';
          }).join('');
          if (emptyBoonNote) {
            emptyBoonNote.textContent = 'Select the starting boons that belong to the chosen primary outlook.';
          }
          boonGrid.querySelectorAll('[data-onboard-boon-box]').forEach(function (checkbox) {
            checkbox.addEventListener('change', function () {
              const boonName = checkbox.getAttribute('data-boon-name') || '';
              boonSelections[outlook][boonName] = checkbox.checked;
              const total = Object.values(boonSelections[outlook]).filter(Boolean).length;
              if (boonCount) {
                boonCount.textContent = String(total);
              }
              syncRankBudgetReadout();
              syncSkillRankPlan();
            });
          });
          const total = Object.values(boonSelections[outlook]).filter(Boolean).length;
          if (boonCount) {
            boonCount.textContent = String(total);
          }
          syncRankBudgetReadout();
        };
        if (outlookSelect) {
          outlookSelect.addEventListener('change', renderBoons);
          renderBoons();
        }

        const attrSelects = Array.from(shell.querySelectorAll('[data-attr-role-select]'));
        const attrSummaryPrimary = shell.querySelector('[data-attr-summary-primary]');
        const attrSummarySecondary = shell.querySelector('[data-attr-summary-secondary]');
        const attrSummaryTertiary = shell.querySelector('[data-attr-summary-tertiary]');
        const attrRoleLimits = { primary: 1, secondary: 1, tertiary: 2 };
        const syncAttributeRoleLimits = function () {
          if (!attrSelects.length) {
            return;
          }
          const counts = { primary: 0, secondary: 0, tertiary: 0 };
          attrSelects.forEach(function (select) {
            const value = String(select.value || '').trim();
            if (counts.hasOwnProperty(value)) {
              counts[value] += 1;
            }
          });
          attrSelects.forEach(function (select) {
            const current = String(select.value || '').trim();
            Array.from(select.options).forEach(function (option) {
              const value = String(option.value || '').trim();
              if (!attrRoleLimits.hasOwnProperty(value)) {
                option.disabled = false;
                return;
              }
              option.disabled = value !== current && counts[value] >= attrRoleLimits[value];
            });
          });
          if (attrSummaryPrimary) {
            attrSummaryPrimary.textContent = counts.primary + ' / 1';
          }
          if (attrSummarySecondary) {
            attrSummarySecondary.textContent = counts.secondary + ' / 1';
          }
          if (attrSummaryTertiary) {
            attrSummaryTertiary.textContent = counts.tertiary + ' / 2';
          }
        };
        attrSelects.forEach(function (select) {
          select.addEventListener('change', syncAttributeRoleLimits);
        });
        syncAttributeRoleLimits();

        const skillRankSelects = Array.from(shell.querySelectorAll('[data-skill-rank-select]'));
        const skillTotalNode = shell.querySelector('[data-skill-rank-total]');
        const skillMinimumNode = shell.querySelector('[data-skill-rank-minimum]');
        const skillRemainingNode = shell.querySelector('[data-character-rank-remaining]');
        const syncSkillRankPlan = function () {
          const budget = syncRankBudgetReadout();
          const skillBudget = Math.max(0, budget.skillCap);
          const totalChecked = skillRankSelects.reduce(function (sum, select) {
            return sum + Math.max(0, Math.min(3, parseInt(select.value || '0', 10) || 0));
          }, 0);
          skillRankSelects.forEach(function (select) {
            const currentValue = Math.max(0, Math.min(3, parseInt(select.value || '0', 10) || 0));
            Array.from(select.options).forEach(function (option) {
              const optionValue = Math.max(0, Math.min(3, parseInt(option.value || '0', 10) || 0));
              const projected = totalChecked - currentValue + optionValue;
              option.disabled = projected > skillBudget;
            });
          });
          if (skillTotalNode) {
            skillTotalNode.textContent = String(totalChecked);
          }
          if (skillMinimumNode) {
            skillMinimumNode.textContent = Math.min(totalChecked, 4) + ' / 4';
          }
          if (skillRemainingNode) {
            skillRemainingNode.textContent = String(Math.max(0, budget.totalCap - budget.abilitySpent - totalChecked));
          }
          setPillAlert(skillTotalNode, totalChecked > skillBudget);
          setPillAlert(skillMinimumNode, totalChecked < 4);
          setPillAlert(skillRemainingNode, (budget.totalCap - budget.abilitySpent - totalChecked) < 0);
        };
        skillRankSelects.forEach(function (select) {
          select.addEventListener('change', syncSkillRankPlan);
        });
        syncSkillRankPlan();

        const techniqueGrid = shell.querySelector('.onboard-technique-grid');
        const techniqueLevelTotalNode = shell.querySelector('[data-technique-level-total]');
        const techniqueLevelCapNode = shell.querySelector('[data-technique-level-cap]');
        const techniquePrimaryNode = shell.querySelector('[data-technique-primary]');
        const techniqueArchetypeSummary = shell.querySelector('[data-technique-archetype-summary]');
        const techniquePrimarySelect = shell.querySelector('[data-technique-primary-select]');
        const techniqueSecondarySelect = shell.querySelector('[data-technique-secondary]');
        const techniqueTertiarySelect = shell.querySelector('[data-technique-tertiary]');
        const techniquePreviewTitle = shell.querySelector('[data-technique-preview-title]');
        const techniquePreviewMeta = shell.querySelector('[data-technique-preview-meta]');
        const techniquePreviewCopy = shell.querySelector('[data-technique-preview-copy]');
        const bladeSmithArsenalRoot = shell.querySelector('[data-blade-smith-arsenal-root]');
        const weaponsmithRoot = shell.querySelector('[data-weaponsmith-root]');
        const weaponsmithPrimarySelect = shell.querySelector('[data-weaponsmith-primary]');
        const weaponsmithSecondarySelect = shell.querySelector('[data-weaponsmith-secondary]');
        const archetypeOptionValues = Array.from(new Set(techniqueRows.map(function (entry) {
          return String(entry && entry.archetype || '').trim();
        }).filter(Boolean)));
        let activeTechniqueRow = null;
        const normalizeOnboardTechniqueKey = function (value) {
          return String(value == null ? '' : value)
            .trim()
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, '_')
            .replace(/^_+|_+$/g, '');
        };
        const isWeaponTechnique = function (entry) {
          if (!entry || typeof entry !== 'object') {
            return false;
          }
          if (entry.is_weapon === true) {
            return true;
          }
          const key = normalizeOnboardTechniqueKey(entry.key || entry.name || '');
          if (key === 'blade_smith' || key === 'weaponsmith') {
            return false;
          }
          const searchable = [
            String(entry.name || '').trim(),
            String(entry.tagline || '').trim(),
            String(entry.keywords || '').trim(),
          ].join(' ').toLowerCase();
          return searchable.indexOf('weapon') >= 0;
        };
        const techniqueRowsInDom = function () {
          return Array.from(shell.querySelectorAll('[data-technique-row]'));
        };
        const bladeSmithArsenalRows = function () {
          return Array.from(shell.querySelectorAll('[data-blade-smith-arsenal-row]'));
        };
        const currentTechniqueSelections = function (excludeRow) {
          return techniqueRowsInDom().reduce(function (names, row) {
            if (excludeRow && row === excludeRow) {
              return names;
            }
            const select = row.querySelector('[data-technique-select]');
            const name = String(select ? select.value || '' : '').trim();
            if (name) {
              names.push(name);
            }
            return names;
          }, []);
        };
        const currentBladeSmithLevel = function () {
          const bladeSmithKey = normalizeOnboardTechniqueKey('Blade Smith');
          return techniqueRowsInDom().reduce(function (highest, row) {
            const select = row.querySelector('[data-technique-select]');
            const levelSelect = row.querySelector('[data-technique-level]');
            const name = String(select ? select.value || '' : '').trim();
            if (normalizeOnboardTechniqueKey(name) !== bladeSmithKey) {
              return highest;
            }
            const levelValue = Math.max(1, Math.min(3, parseInt(levelSelect ? levelSelect.value || '1' : '1', 10) || 1));
            return Math.max(highest, levelValue);
          }, 0);
        };
        const currentWeaponsmithLevel = function () {
          const weaponsmithKey = normalizeOnboardTechniqueKey('Weaponsmith');
          return techniqueRowsInDom().reduce(function (highest, row) {
            const select = row.querySelector('[data-technique-select]');
            const levelSelect = row.querySelector('[data-technique-level]');
            const name = String(select ? select.value || '' : '').trim();
            if (normalizeOnboardTechniqueKey(name) !== weaponsmithKey) {
              return highest;
            }
            const levelValue = Math.max(1, Math.min(3, parseInt(levelSelect ? levelSelect.value || '1' : '1', 10) || 1));
            return Math.max(highest, levelValue);
          }, 0);
        };
        const currentArsenalSelections = function (excludeIndex) {
          const bladeSmithLevel = currentBladeSmithLevel();
          return bladeSmithArsenalRows().reduce(function (names, row, index) {
            const slotIndex = index + 1;
            if (slotIndex > bladeSmithLevel || slotIndex === excludeIndex) {
              return names;
            }
            const select = row.querySelector('[data-blade-smith-arsenal-select]');
            const name = String(select ? select.value || '' : '').trim();
            if (name) {
              names.push(name);
            }
            return names;
          }, []);
        };
        const selectedArchetypeList = function () {
          const picks = [
            techniquePrimarySelect ? String(techniquePrimarySelect.value || '').trim() : '',
            techniqueSecondarySelect ? String(techniqueSecondarySelect.value || '').trim() : '',
            techniqueTertiarySelect ? String(techniqueTertiarySelect.value || '').trim() : '',
          ].filter(Boolean);
          return picks.filter(function (value, index) {
            return picks.indexOf(value) === index;
          });
        };
        const filterTechniqueSelectOptions = function (select) {
          if (!select) {
            return;
          }
          const selectedName = String(select.dataset.selectedName || select.value || '').trim();
          const allowedArchetypes = selectedArchetypeList();
          const selectedKey = normalizeOnboardTechniqueKey(selectedName);
          const reservedArsenal = new Set(currentArsenalSelections().map(normalizeOnboardTechniqueKey));
          select.innerHTML = ['<option value="">Select Technique...</option>'].concat(
            techniqueRows.filter(function (entry) {
              const archetype = String(entry && entry.archetype || '').trim();
              const techniqueName = String(entry && entry.name || '').trim();
              const techniqueKey = normalizeOnboardTechniqueKey(techniqueName);
              if (reservedArsenal.has(techniqueKey) && techniqueKey !== selectedKey) {
                return false;
              }
              return !allowedArchetypes.length || allowedArchetypes.indexOf(archetype) >= 0;
            }).map(function (entry) {
              const name = String(entry && entry.name || '').trim();
              const archetype = String(entry && entry.archetype || '').trim();
              return '<option value="' + escapeHtml(name) + '" data-technique-archetype="' + escapeHtml(archetype) + '"' + (name === selectedName ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
            })
          ).join('');
          if (selectedName && !Array.from(select.options).some(function (option) { return String(option.value || '').trim() === selectedName; })) {
            select.value = '';
          } else if (selectedName) {
            select.value = selectedName;
          }
          select.dataset.selectedName = String(select.value || '').trim();
        };
        const renderBladeSmithArsenal = function () {
          if (!bladeSmithArsenalRoot) {
            return;
          }
          const bladeSmithLevel = currentBladeSmithLevel();
          const learnedTechniqueKeys = new Set(currentTechniqueSelections().map(normalizeOnboardTechniqueKey));
          const weaponOptions = techniqueRows.filter(isWeaponTechnique);
          bladeSmithArsenalRoot.hidden = bladeSmithLevel <= 0;
          bladeSmithArsenalRows().forEach(function (row, index) {
            const slotIndex = index + 1;
            const select = row.querySelector('[data-blade-smith-arsenal-select]');
            if (!select) {
              return;
            }
            const visible = slotIndex <= bladeSmithLevel;
            row.hidden = !visible;
            select.disabled = !visible;
            if (!visible) {
              return;
            }
            const selectedName = String(select.dataset.selectedName || select.value || '').trim();
            const selectedKey = normalizeOnboardTechniqueKey(selectedName);
            const reservedElsewhere = new Set(currentArsenalSelections(slotIndex).map(normalizeOnboardTechniqueKey));
            select.innerHTML = ['<option value="">Select Weapon Technique...</option>'].concat(
              weaponOptions.filter(function (entry) {
                const name = String(entry && entry.name || '').trim();
                const key = normalizeOnboardTechniqueKey(name);
                if (!name) {
                  return false;
                }
                if (learnedTechniqueKeys.has(key) && key !== selectedKey) {
                  return false;
                }
                if (reservedElsewhere.has(key) && key !== selectedKey) {
                  return false;
                }
                return true;
              }).map(function (entry) {
                const name = String(entry && entry.name || '').trim();
                return '<option value="' + escapeHtml(name) + '"' + (name === selectedName ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
              })
            ).join('');
            if (selectedName && !Array.from(select.options).some(function (option) { return String(option.value || '').trim() === selectedName; })) {
              select.value = '';
            } else if (selectedName) {
              select.value = selectedName;
            }
            select.dataset.selectedName = String(select.value || '').trim();
            if (select.dataset.arsenalBound !== 'true') {
              select.dataset.arsenalBound = 'true';
              select.addEventListener('change', function () {
                select.dataset.selectedName = String(select.value || '').trim();
                syncTechniquePlanner();
              });
            }
          });
        };
        const renderWeaponsmithSelections = function () {
          if (!weaponsmithRoot || !weaponsmithPrimarySelect || !weaponsmithSecondarySelect) {
            return;
          }
          const weaponsmithLevel = currentWeaponsmithLevel();
          const learnedTechniqueNames = currentTechniqueSelections();
          const learnedWeaponNames = learnedTechniqueNames.filter(function (name) {
            return normalizeOnboardTechniqueKey(name) !== 'weaponsmith' && isWeaponTechnique(techniqueMap[name] || { name: name });
          });
          const learnedWeaponKeys = new Set(learnedWeaponNames.map(normalizeOnboardTechniqueKey));
          const weaponOptions = techniqueRows.filter(isWeaponTechnique);
          weaponsmithRoot.hidden = weaponsmithLevel <= 0;
          if (weaponsmithLevel <= 0) {
            weaponsmithPrimarySelect.value = '';
            weaponsmithSecondarySelect.value = '';
            weaponsmithPrimarySelect.dataset.selectedName = '';
            weaponsmithSecondarySelect.dataset.selectedName = '';
            return;
          }
          const selectedPrimary = String(weaponsmithPrimarySelect.dataset.selectedName || weaponsmithPrimarySelect.value || '').trim();
          const selectedSecondary = String(weaponsmithSecondarySelect.dataset.selectedName || weaponsmithSecondarySelect.value || '').trim();
          weaponsmithPrimarySelect.innerHTML = ['<option value="">Select Primary Form...</option>'].concat(
            learnedWeaponNames.map(function (name) {
              return '<option value="' + escapeHtml(name) + '"' + (name === selectedPrimary ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
            })
          ).join('');
          weaponsmithSecondarySelect.innerHTML = ['<option value="">Select Secondary Form...</option>'].concat(
            weaponOptions.filter(function (entry) {
              const name = String(entry && entry.name || '').trim();
              const key = normalizeOnboardTechniqueKey(name);
              return !!name && key !== 'weaponsmith' && !learnedWeaponKeys.has(key);
            }).map(function (entry) {
              const name = String(entry && entry.name || '').trim();
              return '<option value="' + escapeHtml(name) + '"' + (name === selectedSecondary ? ' selected' : '') + '>' + escapeHtml(name) + '</option>';
            })
          ).join('');
          if (selectedPrimary && Array.from(weaponsmithPrimarySelect.options).some(function (option) { return String(option.value || '').trim() === selectedPrimary; })) {
            weaponsmithPrimarySelect.value = selectedPrimary;
          } else {
            weaponsmithPrimarySelect.value = '';
          }
          if (selectedSecondary && Array.from(weaponsmithSecondarySelect.options).some(function (option) { return String(option.value || '').trim() === selectedSecondary; })) {
            weaponsmithSecondarySelect.value = selectedSecondary;
          } else {
            weaponsmithSecondarySelect.value = '';
          }
          weaponsmithPrimarySelect.dataset.selectedName = String(weaponsmithPrimarySelect.value || '').trim();
          weaponsmithSecondarySelect.dataset.selectedName = String(weaponsmithSecondarySelect.value || '').trim();
        };
        const resolveTechniqueEntry = function (select) {
          const techniqueName = String(select ? select.value || '' : '').trim();
          if (!techniqueName) {
            return {};
          }
          const mapped = techniqueMap[techniqueName] || {};
          const selectedOption = select && select.selectedOptions && select.selectedOptions.length
            ? select.selectedOptions[0]
            : null;
          const optionArchetype = String(selectedOption ? selectedOption.getAttribute('data-technique-archetype') || '' : '').trim();
          return Object.assign({}, mapped, {
            name: techniqueName,
            archetype: optionArchetype || String(mapped.archetype || '').trim(),
          });
        };
        const renderArchetypeSelect = function (select, options, selectedValue, placeholder) {
          if (!select) {
            return;
          }
          const validSelection = options.indexOf(selectedValue) >= 0 ? selectedValue : '';
          select.innerHTML = ['<option value="">' + escapeHtml(placeholder) + '</option>'].concat(
            options.map(function (label) {
              return '<option value="' + escapeHtml(label) + '"' + (label === validSelection ? ' selected' : '') + '>' + escapeHtml(label) + '</option>';
            })
          ).join('');
        };
        const createAbilityWordRow = function (index, wordValue, costValue) {
          const row = document.createElement('div');
          row.className = 'onboard-ability-word-row';
          row.setAttribute('data-ability-word-row', 'true');
          row.innerHTML = '<input class="onboard-input" type="text" name="ability_word_' + String(index) + '" value="' + escapeHtml(wordValue || '') + '" placeholder="Word ' + String(index) + '">'
            + '<input class="onboard-input onboard-word-cost-input" type="number" min="0" step="1" name="ability_word_cost_' + String(index) + '" value="' + escapeHtml(String(costValue == null ? 0 : costValue)) + '" data-ability-word-cost>';
          return row;
        };
        const updateAbilityWordRows = function () {
          const rows = Array.from(shell.querySelectorAll('[data-ability-word-row]'));
          rows.forEach(function (row, index) {
            const number = index + 1;
            const wordInput = row.querySelector('input[name^="ability_word_"]');
            const costInput = row.querySelector('[data-ability-word-cost]');
            if (wordInput) {
              wordInput.name = 'ability_word_' + String(number);
              wordInput.placeholder = 'Word ' + String(number);
            }
            if (costInput) {
              costInput.name = 'ability_word_cost_' + String(number);
              if (costInput.dataset.costBound !== 'true') {
                costInput.dataset.costBound = 'true';
                costInput.addEventListener('input', syncSkillRankPlan);
                costInput.addEventListener('change', syncSkillRankPlan);
              }
            }
          });
          if (abilityWordCountInput) {
            abilityWordCountInput.value = String(rows.length);
          }
        };
        const createTechniqueRow = function (nameValue, levelValue) {
          const row = document.createElement('div');
          row.className = 'onboard-technique-row';
          row.setAttribute('data-technique-row', 'true');
          row.innerHTML = '<div class="onboard-technique-slot">Technique Slot</div>'
            + '<div class="onboard-technique-top">'
            + '<select class="onboard-select" data-technique-select><option value="">Select Technique...</option></select>'
            + '<select class="onboard-select" data-technique-level><option value="1">Level I</option><option value="2">Level II</option><option value="3">Level III</option></select>'
            + '<div class="onboard-choice-pill" data-technique-archetype>Archetype // Unassigned</div>'
            + '</div>'
            + '<div class="onboard-row-actions"><button class="btn secondary onboard-inline-btn" type="button" data-remove-technique-row>Delete Slot</button></div>';
          const select = row.querySelector('[data-technique-select]');
          const levelSelect = row.querySelector('[data-technique-level]');
          if (select) {
            select.dataset.selectedName = String(nameValue || '').trim();
          }
          if (levelSelect) {
            levelSelect.value = String(levelValue || '1');
          }
          return row;
        };
        const updateTechniqueRowLabels = function () {
          const rows = techniqueRowsInDom();
          rows.forEach(function (row, index) {
            const slot = row.querySelector('.onboard-technique-slot');
            const nameSelect = row.querySelector('[data-technique-select]');
            const levelSelect = row.querySelector('[data-technique-level]');
            const removeButton = row.querySelector('[data-remove-technique-row]');
            if (slot) {
              slot.textContent = 'Technique Slot ' + String(index + 1);
            }
            if (nameSelect) {
              nameSelect.name = 'technique_name_' + String(index + 1);
            }
            if (levelSelect) {
              levelSelect.name = 'technique_level_' + String(index + 1);
            }
            if (removeButton) {
              removeButton.disabled = rows.length <= 2;
            }
          });
          if (techniqueSlotCountInput) {
            techniqueSlotCountInput.value = String(rows.length);
          }
        };
        const updateTechniquePreview = function (row) {
          const targetRow = row || activeTechniqueRow || techniqueRowsInDom()[0] || null;
          activeTechniqueRow = targetRow;
          if (!targetRow) {
            return;
          }
          const select = targetRow.querySelector('[data-technique-select]');
          const levelSelect = targetRow.querySelector('[data-technique-level]');
          const techniqueName = String(select ? select.value || '' : '').trim();
          const levelValue = Math.max(1, Math.min(3, parseInt(levelSelect ? levelSelect.value || '1' : '1', 10) || 1));
          const entry = resolveTechniqueEntry(select);
          techniqueRowsInDom().forEach(function (candidate) {
            candidate.classList.toggle('active', candidate === targetRow);
          });
          if (!techniqueName) {
            if (techniquePreviewTitle) {
              techniquePreviewTitle.textContent = 'Select A Technique';
            }
            if (techniquePreviewMeta) {
              techniquePreviewMeta.textContent = 'Assigned Level // Unset';
            }
            if (techniquePreviewCopy) {
              techniquePreviewCopy.textContent = 'Pick a technique on the left to preview what it does at the currently assigned level.';
            }
            return;
          }
          const levelName = String(entry['level_' + levelValue + '_name'] || '').trim() || ('Level ' + levelValue);
          const levelDescription = String(entry['level_' + levelValue + '_description'] || '').trim() || 'No level description was available.';
          if (techniquePreviewTitle) {
            techniquePreviewTitle.textContent = techniqueName;
          }
          if (techniquePreviewMeta) {
            techniquePreviewMeta.textContent = String(entry.archetype || 'Unassigned') + ' // Level ' + levelValue + ' // ' + levelName;
          }
          if (techniquePreviewCopy) {
            techniquePreviewCopy.textContent = levelDescription + (entry.keywords ? '\n\nKeywords // ' + String(entry.keywords).trim() : '');
          }
        };
        const bindTechniqueRow = function (row) {
          if (!row || row.dataset.techniqueBound === 'true') {
            return;
          }
          row.dataset.techniqueBound = 'true';
          const select = row.querySelector('[data-technique-select]');
          const level = row.querySelector('[data-technique-level]');
          const removeButton = row.querySelector('[data-remove-technique-row]');
          if (select) {
            filterTechniqueSelectOptions(select);
            select.addEventListener('change', function () {
              select.dataset.selectedName = String(select.value || '').trim();
              activeTechniqueRow = row;
              syncTechniquePlanner();
            });
          }
          if (level) {
            level.addEventListener('change', function () {
              activeTechniqueRow = row;
              syncTechniquePlanner();
            });
          }
          if (removeButton) {
            removeButton.addEventListener('click', function () {
              if (techniqueRowsInDom().length <= 2) {
                return;
              }
              if (activeTechniqueRow === row) {
                activeTechniqueRow = null;
              }
              row.remove();
              updateTechniqueRowLabels();
              syncTechniquePlanner();
            });
          }
          row.addEventListener('click', function () {
            activeTechniqueRow = row;
            updateTechniquePreview(row);
          });
        };
        const syncArchetypeSelectOptions = function () {
          const primaryValue = techniquePrimarySelect ? String(techniquePrimarySelect.value || '').trim() : '';
          const secondaryValue = techniqueSecondarySelect ? String(techniqueSecondarySelect.value || '').trim() : '';
          if (techniqueSecondarySelect) {
            renderArchetypeSelect(techniqueSecondarySelect, archetypeOptionValues.filter(function (label) { return label !== primaryValue; }), secondaryValue, 'Unassigned');
          }
          const tertiaryValue = techniqueTertiarySelect ? String(techniqueTertiarySelect.value || '').trim() : '';
          if (techniqueTertiarySelect) {
            renderArchetypeSelect(techniqueTertiarySelect, archetypeOptionValues.filter(function (label) {
              return label !== primaryValue && label !== String(techniqueSecondarySelect ? techniqueSecondarySelect.value || '' : '').trim();
            }), tertiaryValue, 'Unassigned');
          }
        };
        const syncTechniquePlanner = function () {
          const configuredArchetypes = selectedArchetypeList();
          const rows = techniqueRowsInDom();
          let levelTotal = 0;
          renderBladeSmithArsenal();
          renderWeaponsmithSelections();
          rows.forEach(function (row) {
            const select = row.querySelector('[data-technique-select]');
            filterTechniqueSelectOptions(select);
          });
          rows.forEach(function (row) {
            const select = row.querySelector('[data-technique-select]');
            const levelSelect = row.querySelector('[data-technique-level]');
            const archetypePill = row.querySelector('[data-technique-archetype]');
            const techniqueName = String(select ? select.value || '' : '').trim();
            if (!techniqueName) {
              if (levelSelect) {
                levelSelect.disabled = true;
                levelSelect.value = '1';
              }
              if (archetypePill) {
                archetypePill.textContent = 'Archetype // Unassigned';
              }
              return;
            }
            const levelValue = Math.max(1, Math.min(3, parseInt(levelSelect ? levelSelect.value || '1' : '1', 10) || 1));
            if (levelSelect) {
              levelSelect.disabled = false;
            }
            levelTotal += levelValue;
            const techniqueEntry = resolveTechniqueEntry(select);
            const archetypeName = String(techniqueEntry.archetype || '').trim() || 'Unassigned';
            if (archetypePill) {
              archetypePill.textContent = 'Archetype // ' + archetypeName;
            }
          });
          setNodeText(techniqueLevelTotalNode, levelTotal);
          setNodeText(techniqueLevelCapNode, '5');
          setPillAlert(techniqueLevelTotalNode, levelTotal > 5);
          setPillAlert(techniqueLevelCapNode, levelTotal > 5);
          const primaryArchetype = configuredArchetypes[0] || '';
          setNodeText(techniquePrimaryNode, primaryArchetype || 'Unassigned');
          setPillAlert(techniquePrimaryNode, !primaryArchetype);
          if (techniqueArchetypeSummary) {
            techniqueArchetypeSummary.innerHTML = configuredArchetypes.length
              ? configuredArchetypes.map(function (label) {
                  return '<div class="onboard-choice-pill">' + escapeHtml(label) + '</div>';
                }).join('')
              : '<div class="onboard-choice-pill">No Archetypes Selected</div>';
          }
          updateTechniquePreview(activeTechniqueRow);
        };
        if (techniquePrimarySelect) {
          techniquePrimarySelect.addEventListener('change', function () {
            syncArchetypeSelectOptions();
            syncTechniquePlanner();
          });
        }
        if (techniqueSecondarySelect) {
          techniqueSecondarySelect.addEventListener('change', function () {
            syncArchetypeSelectOptions();
            syncTechniquePlanner();
          });
        }
        if (techniqueTertiarySelect) {
          techniqueTertiarySelect.addEventListener('change', syncTechniquePlanner);
        }
        if (addAbilityWordButton) {
          addAbilityWordButton.addEventListener('click', function () {
            const grid = shell.querySelector('.onboard-ability-word-grid');
            if (!grid) {
              return;
            }
            const nextIndex = Array.from(grid.querySelectorAll('[data-ability-word-row]')).length + 1;
            grid.appendChild(createAbilityWordRow(nextIndex, '', 0));
            updateAbilityWordRows();
            syncSkillRankPlan();
          });
        }
        if (addTechniqueRowButton) {
          addTechniqueRowButton.addEventListener('click', function () {
            if (!techniqueGrid || techniqueRowsInDom().length >= 8) {
              return;
            }
            const row = createTechniqueRow('', '1');
            techniqueGrid.appendChild(row);
            bindTechniqueRow(row);
            updateTechniqueRowLabels();
            syncTechniquePlanner();
          });
        }
        if (weaponsmithPrimarySelect) {
          weaponsmithPrimarySelect.addEventListener('change', function () {
            weaponsmithPrimarySelect.dataset.selectedName = String(weaponsmithPrimarySelect.value || '').trim();
            syncTechniquePlanner();
          });
        }
        if (weaponsmithSecondarySelect) {
          weaponsmithSecondarySelect.addEventListener('change', function () {
            weaponsmithSecondarySelect.dataset.selectedName = String(weaponsmithSecondarySelect.value || '').trim();
            syncTechniquePlanner();
          });
        }
        updateAbilityWordRows();
        techniqueRowsInDom().forEach(bindTechniqueRow);
        updateTechniqueRowLabels();
        syncArchetypeSelectOptions();
        syncTechniquePlanner();
      };
        const syncUnstructuredFlows = function (scope) {
        const root = scope || document;
        root.querySelectorAll("[data-unstructured-grid]").forEach(function (grid) {
          if (!grid.offsetParent) {
            return;
          }
          const skillsColumn = grid.querySelector("[data-unstructured-skills-column]");
          const flowColumn = grid.querySelector("[data-unstructured-flow-column]");
          if (!skillsColumn || !flowColumn) {
            return;
          }
          const boonCards = Array.from(flowColumn.querySelectorAll('[data-boon-collapse="auto"]'));
          if (boonCards.length && grid.dataset.boonAutoStateApplied !== 'true') {
            const priorStates = boonCards.map(function (card) {
              return card.hasAttribute('open');
            });
            boonCards.forEach(function (card) {
              card.setAttribute('open', '');
            });
            const shouldCollapseBoons = flowColumn.offsetHeight > skillsColumn.offsetHeight;
            boonCards.forEach(function (card, index) {
              if (shouldCollapseBoons) {
                card.removeAttribute('open');
              } else if (priorStates[index]) {
                card.setAttribute('open', '');
              }
            });
            grid.dataset.boonAutoStateApplied = 'true';
          }
          grid.classList.toggle("bond-actions-spill", flowColumn.offsetHeight >= skillsColumn.offsetHeight);
        });
      };
      const initAdvancementShell = function (shell) {
        const characterKey = shell.getAttribute('data-character-name') || 'unknown';
        const storageKey = 'altimit-advancements::' + characterKey;
        const chosenScore = shell.querySelector('[data-adv-summary="chosen"] .score');
        const totalScore = shell.querySelector('[data-adv-summary="total"] .score');
        const tierOneProgress = shell.querySelector('[data-adv-tier-progress="0"]');
        const totalMax = parseInt(shell.getAttribute('data-total-max') || '0', 10) || 0;
        const tierMax = parseInt(shell.getAttribute('data-tier-max') || '7', 10) || 7;
        const buttons = Array.from(shell.querySelectorAll('.advancement-marker'));
        const selects = Array.from(shell.querySelectorAll('.advancement-select'));
        const stateForMarker = function (marker) {
          if (marker === '◆' || marker === '⬘') {
            return 'filled';
          }
          if (marker === '◈') {
            return 'double';
          }
          return 'empty';
        };
        const symbolForState = function (state) {
          if (state === 'filled') {
            return '◆';
          }
          if (state === 'double') {
            return '◈';
          }
          return '◇';
        };
        const weightForState = function (state) {
          if (state === 'double') {
            return 2;
          }
          if (state === 'filled') {
            return 1;
          }
          return 0;
        };
        const buttonBySlotKey = new Map();
        const selectBySlotKey = new Map();
        const createEmptyAdvancementEffects = function () {
          return {
            characterRanks: 0,
            techniqueLevels: 0,
            highestAttribute: 0,
            outlooks: 0,
            boons: 0,
            roleAttributes: {
              primary: 0,
              secondary: 0,
              tertiary: 0,
            },
            attributes: {
              body: 0,
              talent: 0,
              spirit: 0,
              mind: 0,
            },
          };
        };
        const normalizeAttributeChoice = function (value) {
          const lowered = String(value || '').trim().toLowerCase();
          if (lowered === 'body' || lowered === 'talent' || lowered === 'spirit' || lowered === 'mind') {
            return lowered;
          }
          return '';
        };
        buttons.forEach(function (button) {
          button.dataset.baseDisabled = button.disabled ? 'true' : 'false';
          buttonBySlotKey.set(button.dataset.slotKey || '', button);
        });
        selects.forEach(function (select) {
          selectBySlotKey.set(select.dataset.slotKey || '', select);
          if (!select.dataset.optionJson) {
            select.dataset.optionJson = JSON.stringify(
              Array.from(select.options).map(function (option) {
                return {
                  value: option.value || '',
                  label: option.textContent || '',
                };
              })
            );
          }
        });
        let activeChoiceButton = null;
        let activeChoiceSelect = null;
        const choiceOverlay = document.createElement('div');
        choiceOverlay.className = 'advancement-choice-overlay';
        choiceOverlay.hidden = true;
        choiceOverlay.innerHTML = ''
          + '<div class="advancement-choice-dialog" role="dialog" aria-modal="true" aria-label="Choose Advancement Option">'
          + '<div class="advancement-choice-title" data-adv-choice-title>Choose Option</div>'
          + '<div class="advancement-choice-subtitle" data-adv-choice-subtitle></div>'
          + '<div class="advancement-choice-grid" data-adv-choice-grid></div>'
          + '<div class="advancement-choice-actions"><button class="btn secondary" type="button" data-adv-choice-cancel>Cancel</button></div>'
          + '</div>';
        document.body.appendChild(choiceOverlay);
        const tierLabelForIndex = function (value) {
          const labels = ['Tier I', 'Tier II', 'Tier III', 'Tier IV', 'Tier V', 'Tier VI', 'Tier VII'];
          const index = Math.max(0, parseInt(value || '0', 10) || 0);
          return labels[index] || ('Tier ' + String(index + 1));
        };
        const advancementLocationLabel = function (button) {
          if (button && button.dataset.advancementBonus === 'true') {
            return 'Bonus Advancement';
          }
          return tierLabelForIndex(button && button.dataset ? (button.dataset.tierIndex || '0') : '0');
        };
        const describeAdvancementState = function (state, choiceKind, choiceValue) {
          const cleanedChoice = String(choiceValue || '').trim();
          if (state === 'empty') {
            return 'Cleared';
          }
          let detail = cleanedChoice;
          if (choiceKind === 'technique_or_highest_attribute') {
            if (/highest\s+attribute/i.test(cleanedChoice)) {
              detail = 'Highest Attribute (2 / 2)';
            } else {
              detail = state === 'double' ? 'Technique Level (2 / 2)' : 'Technique Level (1 / 2)';
            }
          } else if (!detail) {
            if (choiceKind === 'character_rank' || choiceKind === 'skill_or_ability') {
              detail = '+ Character Rank';
            }
          }
          return (state === 'double' ? 'Double Selected' : 'Selected') + (detail ? ' ? ' + detail : '');
        };
        const advancementChoiceDisplayText = function (choiceKind, state, choiceValue) {
          const cleanedChoice = String(choiceValue || '').trim();
          if (state === 'empty') {
            return 'Selection Required';
          }
          if (choiceKind === 'technique_or_highest_attribute') {
            if (/highest\s+attribute/i.test(cleanedChoice)) {
              return 'Highest Attribute (2 / 2)';
            }
            return state === 'double' ? 'Technique Level (2 / 2)' : 'Technique Level (1 / 2)';
          }
          if (choiceKind === 'character_rank' || choiceKind === 'skill_or_ability') {
            return cleanedChoice || '+ Character Rank';
          }
          return cleanedChoice || 'Selection Required';
        };
                const collapseSelectLayout = function (select) {
          const cell = select.closest('.advancement-tier-cell');
          if (cell) {
            cell.classList.remove('is-expanded');
          }
          select.classList.remove('is-expanded');
        };
        const expandSelectLayout = function (select) {
          const cell = select.closest('.advancement-tier-cell');
          if (cell) {
            cell.classList.add('is-expanded');
          }
          select.classList.add('is-expanded');
        };
        const readChoiceValue = function (button, useInitial) {
          const slotKey = button.dataset.slotKey || '';
          const select = selectBySlotKey.get(slotKey) || null;
          if (select) {
            return useInitial ? (select.dataset.initialChoice || '') : (select.value || '');
          }
          const staticChoice = button.parentElement ? button.parentElement.querySelector('.advancement-static-choice') : null;
          if (staticChoice) {
            return useInitial ? (staticChoice.dataset.initialChoice || staticChoice.textContent || '') : (staticChoice.textContent || '');
          }
          return '';
        };
        const displayChoiceText = function (button, text, isDisabled) {
          const slotKey = button.dataset.slotKey || '';
          const display = shell.querySelector('[data-slot-choice-display="' + CSS.escape(slotKey) + '"]');
          if (!display) {
            return;
          }
          display.textContent = String(text || '').trim() || 'Selection Required';
          display.classList.toggle('is-disabled', !!isDisabled);
        };
        const choiceOptionsForButton = function (button) {
          const slotKey = button.dataset.slotKey || '';
          const select = selectBySlotKey.get(slotKey) || null;
          if (!select) {
            return [];
          }
          return Array.from(select.options).map(function (option) {
            return {
              value: String(option.value || '').trim(),
              label: String(option.textContent || '').trim(),
            };
          }).filter(function (option) {
            return option.value;
          });
        };
        const collectAdvancementEffects = function (useInitial) {
          const effects = createEmptyAdvancementEffects();
          buttons.forEach(function (button) {
            const buttonState = useInitial
              ? stateForMarker(button.dataset.initialMarker || '◇')
              : (button.dataset.state || 'empty');
            if (buttonState === 'empty') {
              return;
            }
            const choiceKind = String(button.dataset.choiceKind || '').trim();
            const choiceValue = String(readChoiceValue(button, useInitial) || '').trim();
            if (choiceKind === 'character_rank' || choiceKind === 'skill_or_ability') {
              effects.characterRanks += 1;
              return;
            }
            const bonusRole = String(button.dataset.bonusRole || '').trim();
            if (bonusRole === 'primary' || bonusRole === 'secondary' || bonusRole === 'tertiary') {
              effects.roleAttributes[bonusRole] = (effects.roleAttributes[bonusRole] || 0) + 1;
              return;
            }
            if (choiceKind === 'attribute') {
              const attributeKey = normalizeAttributeChoice(choiceValue);
              if (attributeKey) {
                effects.attributes[attributeKey] = (effects.attributes[attributeKey] || 0) + 1;
              }
              return;
            }
            if (choiceKind === 'boon_or_outlook') {
              if (/outlook/i.test(choiceValue)) {
                effects.outlooks += 1;
              } else if (/boon/i.test(choiceValue)) {
                effects.boons += 1;
              }
              return;
            }
            if (choiceKind === 'learned_technique_level') {
              effects.techniqueLevels += weightForState(buttonState);
              return;
            }
            if (choiceKind === 'technique_or_highest_attribute') {
              const resolvedChoice = choiceValue || (buttonState === 'double' ? '+1 Highest Attribute' : '+1 Technique');
              if (/highest\s+attribute/i.test(resolvedChoice)) {
                effects.highestAttribute += 1;
              } else if (/technique/i.test(resolvedChoice)) {
                effects.techniqueLevels += weightForState(buttonState);
              }
            }
          });
          return effects;
        };
        const applyAdvancementEffects = function () {
          const payload = {
            current: collectAdvancementEffects(false),
            initial: collectAdvancementEffects(true),
          };
          shell.__advancementEffects = payload;
          const characterShell = shell.closest('[data-character-editor-shell]');
          if (characterShell && typeof characterShell.__applyAdvancementEffects === 'function') {
            characterShell.__applyAdvancementEffects(payload);
          }
        };
        const applyTierEditorChanges = function (tierIndex, changes) {
          const tierKey = String(tierIndex == null ? '' : tierIndex).trim();
          const nextChanges = changes && typeof changes === 'object' ? changes : {};
          const details = [];
          buttons.forEach(function (button) {
            if (String(button.dataset.tierIndex || '') !== tierKey) {
              return;
            }
            const slotKey = button.dataset.slotKey || '';
            if (!Object.prototype.hasOwnProperty.call(nextChanges, slotKey)) {
              return;
            }
            const select = selectBySlotKey.get(slotKey) || null;
            if (!select) {
              return;
            }
            const previousChoice = String(select.value || '').trim();
            const nextChoice = String(nextChanges[slotKey] || '').trim();
            if (!nextChoice || nextChoice === previousChoice) {
              return;
            }
            select.value = nextChoice;
            if ((button.dataset.choiceKind || '') === 'technique_or_highest_attribute') {
              button.dataset.state = /highest\s+attribute/i.test(nextChoice) ? 'double' : 'filled';
            }
            details.push((button.dataset.rowLabel || 'Advancement') + ': ' + (previousChoice || 'Unselected') + ' â†’ ' + nextChoice);
          });
          syncAttributeChoiceOptions();
          syncSummary();
          persist();
          if (details.length) {
            appendCharacterChangelog(characterKey, {
              summary: tierLabelForIndex(tierKey) + ' advancement choices updated',
              details: details,
            });
          }
        };
        shell.__getTierEditorRows = function (tierIndex) {
          const tierKey = String(tierIndex == null ? '' : tierIndex).trim();
          const rows = [];
          buttons.forEach(function (button) {
            if (String(button.dataset.tierIndex || '') !== tierKey) {
              return;
            }
            if ((button.dataset.state || 'empty') === 'empty') {
              return;
            }
            const slotKey = button.dataset.slotKey || '';
            const select = selectBySlotKey.get(slotKey) || null;
            rows.push({
              slotKey: slotKey,
              rowLabel: String(button.dataset.rowLabel || 'Advancement').trim(),
              choiceKind: String(button.dataset.choiceKind || '').trim(),
              value: String(readChoiceValue(button, false) || '').trim(),
              options: select ? choiceOptionsForButton(button) : [],
            });
          });
          return rows;
        };
        shell.__applyTierEditorChanges = applyTierEditorChanges;
        const syncAttributeChoiceOptions = function () {
          const attributeSelects = selects.filter(function (select) {
            return (select.dataset.choiceKind || '') === 'attribute';
          });
          const tierKeys = Array.from(new Set(attributeSelects.map(function (select) {
            return select.dataset.tierIndex || '';
          }).filter(Boolean)));
          tierKeys.forEach(function (tierKey) {
            const tierSelects = attributeSelects.filter(function (select) {
              return (select.dataset.tierIndex || '') === tierKey;
            });
            const selectedOwnerByKey = new Map();
            const activeSelections = tierSelects
              .map(function (select) {
                const button = buttonBySlotKey.get(select.dataset.slotKey || '');
                if (!button || button.disabled || (button.dataset.state || 'empty') === 'empty') {
                  return '';
                }
                const value = (select.value || '').trim();
                const key = value.toLowerCase();
                if (key && !selectedOwnerByKey.has(key)) {
                  selectedOwnerByKey.set(key, select.dataset.slotKey || '');
                }
                return value;
              })
              .filter(Boolean);
            const activeSelectionSet = new Set(activeSelections.map(function (value) {
              return value.toLowerCase();
            }));
            tierSelects.forEach(function (select) {
              const currentValue = (select.value || '').trim();
              const currentKey = currentValue.toLowerCase();
              let optionPayload = [];
              try {
                optionPayload = JSON.parse(select.dataset.optionJson || '[]');
              } catch (error) {
                optionPayload = [];
              }
              const availableOptions = optionPayload.filter(function (option) {
                const value = (option.value || '').trim();
                if (!value) {
                  return true;
                }
                const key = value.toLowerCase();
                const isOwnedByCurrentSelect = selectedOwnerByKey.get(key) === (select.dataset.slotKey || '');
                return (key === currentKey && isOwnedByCurrentSelect) || !activeSelectionSet.has(key);
              });
              const priorValue = select.value;
              select.innerHTML = '';
              availableOptions.forEach(function (option) {
                const element = document.createElement('option');
                element.value = option.value || '';
                element.textContent = option.label || option.value || '';
                select.appendChild(element);
              });
              if (availableOptions.some(function (option) { return (option.value || '') === priorValue; })) {
                select.value = priorValue;
              } else {
                select.value = '';
              }
            });
          });
        };
        const updateMarkerVisual = function (button) {
          const state = button.dataset.state || 'empty';
          button.textContent = symbolForState(state);
          button.classList.toggle('is-empty', state === 'empty');
          button.classList.toggle('is-filled', state === 'filled');
          button.classList.toggle('is-double', state === 'double');
          const select = button.parentElement ? button.parentElement.querySelector('.advancement-select') : null;
          const staticChoice = button.parentElement ? button.parentElement.querySelector('.advancement-static-choice') : null;
          if (select) {
            const enabled = state !== 'empty' && !button.disabled;
            select.disabled = !enabled;
            if (button.dataset.choiceKind === 'technique_or_highest_attribute') {
              if (state === 'double' && !select.value) {
                select.value = '+1 Highest Attribute';
              } else if (state === 'filled' && (!select.value || select.value === '+1 Highest Attribute')) {
                select.value = '+1 Technique';
              } else if (state === 'empty') {
                select.value = '';
              }
            } else if (state === 'empty') {
              select.value = '';
            }
            displayChoiceText(button, advancementChoiceDisplayText(button.dataset.choiceKind || '', state, select.value || ''), !enabled);
          }
          if (staticChoice) {
            staticChoice.classList.toggle('is-disabled', state === 'empty' || button.disabled);
          }
        };
        const totalsSnapshot = function () {
          let total = 0;
          let tierOne = 0;
          buttons.forEach(function (button) {
            if (button.dataset.advancementBonus === 'true') {
              return;
            }
            const weight = weightForState(button.dataset.state || 'empty');
            total += weight;
            if ((button.dataset.tierIndex || '') === '0') {
              tierOne += weight;
            }
          });
          return {
            total: total,
            tierOne: tierOne,
          };
        };
        const nextAllowedState = function (button) {
          const states = (button.dataset.states || 'empty|filled').split('|');
          const currentState = button.dataset.state || 'empty';
          if (currentState !== 'empty') {
            return currentState;
          }
          const currentIndex = Math.max(0, states.indexOf(currentState));
          const currentWeight = weightForState(currentState);
          if (button.dataset.advancementBonus === 'true') {
            for (let offset = 1; offset <= states.length; offset += 1) {
              const candidate = states[(currentIndex + offset) % states.length] || currentState;
              if (candidate !== currentState) {
                return candidate;
              }
            }
            return currentState;
          }
          const snapshot = totalsSnapshot();
          for (let offset = 1; offset <= states.length; offset += 1) {
            const candidate = states[(currentIndex + offset) % states.length] || currentState;
            const candidateWeight = weightForState(candidate);
            const projectedTotal = snapshot.total - currentWeight + candidateWeight;
            if (projectedTotal > totalMax) {
              continue;
            }
            return candidate;
          }
          return currentState;
        };
        const closeChoiceOverlay = function () {
          choiceOverlay.hidden = true;
          choiceOverlay.setAttribute('hidden', '');
          choiceOverlay.style.display = 'none';
          activeChoiceButton = null;
          activeChoiceSelect = null;
          const grid = choiceOverlay.querySelector('[data-adv-choice-grid]');
          if (grid) {
            grid.innerHTML = '';
          }
        };
        const commitChoiceSelection = function (button, select, choiceValue) {
          const previousState = button.dataset.state || 'empty';
          const previousChoice = (select.value || '').trim();
          const choiceKind = String(button.dataset.choiceKind || '').trim();
          const chosen = String(choiceValue || '').trim();
          if (!chosen) {
            closeChoiceOverlay();
            return;
          }
          select.value = chosen;
          if (choiceKind === 'technique_or_highest_attribute') {
            if (/highest\s+attribute/i.test(chosen)) {
              button.dataset.state = 'double';
            } else {
              button.dataset.state = previousState === 'filled' ? 'double' : 'filled';
            }
          } else {
            button.dataset.state = 'filled';
          }
          syncAttributeChoiceOptions();
          syncSummary();
          persist();
          closeChoiceOverlay();
          appendCharacterChangelog(characterKey, {
            summary: 'Advancement updated',
            details: [
              advancementLocationLabel(button) + ' // '
              + (button.dataset.rowLabel || 'Advancement')
              + ': '
              + describeAdvancementState(previousState, choiceKind, previousChoice)
              + ' â†’ '
              + describeAdvancementState(button.dataset.state || 'empty', choiceKind, chosen),
            ],
          });
        };
        const openChoiceOverlay = function (button, select) {
          if (!select) {
            return;
          }
          let options = Array.from(select.options).map(function (option) {
            return {
              value: String(option.value || '').trim(),
              label: String(option.textContent || '').trim(),
            };
          }).filter(function (option) {
            return option.value;
          });
          if ((button.dataset.choiceKind || '') === 'technique_or_highest_attribute') {
            const currentState = button.dataset.state || 'empty';
            options = currentState === 'filled'
              ? [
                  { value: '+1 Technique', label: '+1 Technique Level Again (2 / 2)' },
                  { value: '+1 Highest Attribute', label: '+1 Highest Attribute (2 / 2)' },
                ]
              : [
                  { value: '+1 Technique', label: '+1 Technique Level (1 / 2)' },
                  { value: '+1 Highest Attribute', label: '+1 Highest Attribute (2 / 2)' },
                ];
          }
          if (!options.length) {
            return;
          }
          activeChoiceButton = button;
          activeChoiceSelect = select;
          const titleNode = choiceOverlay.querySelector('[data-adv-choice-title]');
          const subtitleNode = choiceOverlay.querySelector('[data-adv-choice-subtitle]');
          const grid = choiceOverlay.querySelector('[data-adv-choice-grid]');
          if (titleNode) {
            titleNode.textContent = button.dataset.rowLabel || 'Choose Advancement Option';
          }
          if (subtitleNode) {
            subtitleNode.textContent = tierLabelForIndex(button.dataset.tierIndex || '0');
          }
          if (grid) {
            grid.innerHTML = '';
            options.forEach(function (option) {
              const choiceButton = document.createElement('button');
              choiceButton.type = 'button';
              choiceButton.className = 'advancement-choice-button';
              choiceButton.textContent = option.label || option.value;
              choiceButton.addEventListener('click', function () {
                commitChoiceSelection(button, select, option.value);
              });
              grid.appendChild(choiceButton);
            });
          }
          choiceOverlay.hidden = false;
          choiceOverlay.removeAttribute('hidden');
          choiceOverlay.style.display = '';
        };
        const cancelChoiceButton = choiceOverlay.querySelector('[data-adv-choice-cancel]');
        if (cancelChoiceButton) {
          cancelChoiceButton.addEventListener('click', closeChoiceOverlay);
        }
        choiceOverlay.addEventListener('click', function (event) {
          if (event.target === choiceOverlay) {
            closeChoiceOverlay();
          }
        });
        const syncDisabledStates = function () {
          const snapshot = totalsSnapshot();
          const capReached = snapshot.total >= totalMax;
          buttons.forEach(function (button) {
            const baseDisabled = button.dataset.baseDisabled === 'true';
            const state = button.dataset.state || 'empty';
            const isBonus = button.dataset.advancementBonus === 'true';
            button.disabled = baseDisabled || (!isBonus && capReached && state === 'empty');
            updateMarkerVisual(button);
          });
        };
        const syncSummary = function () {
          const snapshot = totalsSnapshot();
          const total = snapshot.total;
          const tierOne = snapshot.tierOne;
          if (chosenScore) {
            chosenScore.textContent = String(total);
          }
          if (totalScore) {
            totalScore.textContent = String(totalMax);
          }
          if (tierOneProgress) {
            tierOneProgress.textContent = tierOne + ' / ' + tierMax;
          }
          syncDisabledStates();
          applyAdvancementEffects();
        };
        const persist = function () {
          const payload = {
            markers: Object.fromEntries(buttons.map(function (button) {
              return [button.dataset.slotKey, button.dataset.state || 'empty'];
            })),
            choices: Object.fromEntries(selects.map(function (select) {
              return [select.dataset.slotKey, select.value || ''];
            })),
          };
          try {
            window.localStorage.setItem(storageKey, JSON.stringify(payload));
          } catch (error) {}
        };
        try {
          const raw = window.localStorage.getItem(storageKey);
          if (raw) {
            const payload = JSON.parse(raw);
            buttons.forEach(function (button) {
              const storedState = payload && payload.markers ? payload.markers[button.dataset.slotKey] : '';
              button.dataset.state = storedState || stateForMarker(button.dataset.initialMarker || '◇');
            });
            selects.forEach(function (select) {
              const storedChoice = payload && payload.choices ? payload.choices[select.dataset.slotKey] : '';
              if (storedChoice) {
                select.value = storedChoice;
              }
            });
          } else {
            buttons.forEach(function (button) {
              button.dataset.state = stateForMarker(button.dataset.initialMarker || '◇');
            });
          }
        } catch (error) {
          buttons.forEach(function (button) {
            button.dataset.state = stateForMarker(button.dataset.initialMarker || '◇');
          });
        }
        buttons.forEach(function (button) {
          updateMarkerVisual(button);
          button.addEventListener('click', function () {
            if (button.disabled) {
              return;
            }
            const currentState = button.dataset.state || 'empty';
            const slotKey = button.dataset.slotKey || '';
            const select = selectBySlotKey.get(slotKey) || null;
            if (currentState !== 'empty') {
              if ((button.dataset.choiceKind || '') === 'technique_or_highest_attribute' && currentState === 'filled' && select && Array.from(select.options).some(function (option) {
                return String(option.value || '').trim();
              })) {
                openChoiceOverlay(button, select);
              }
              return;
            }
            if (select && Array.from(select.options).some(function (option) {
              return String(option.value || '').trim();
            })) {
              openChoiceOverlay(button, select);
              return;
            }
            const previousState = button.dataset.state || 'empty';
            const previousChoice = select ? (select.value || '').trim() : '';
            const nextState = nextAllowedState(button);
            if (nextState === (button.dataset.state || 'empty')) {
              return;
            }
            button.dataset.state = nextState;
            syncAttributeChoiceOptions();
            syncSummary();
            persist();
            const nextChoice = select ? (select.value || '').trim() : '';
            appendCharacterChangelog(characterKey, {
              summary: 'Advancement updated',
              details: [
                advancementLocationLabel(button) + ' // '
                + (button.dataset.rowLabel || 'Advancement')
                + ': '
                + describeAdvancementState(previousState, button.dataset.choiceKind || '', previousChoice)
                + ' → '
                + describeAdvancementState(button.dataset.state || 'empty', button.dataset.choiceKind || '', nextChoice),
              ],
            });
          });
        });
        selects.forEach(function (select) {
          select.addEventListener('mousedown', function () {
            select.dataset.previousValue = select.value || '';
            expandSelectLayout(select);
          });
          select.addEventListener('click', function () {
            if (typeof select.dataset.previousValue === 'undefined') {
              select.dataset.previousValue = select.value || '';
            }
            expandSelectLayout(select);
          });
          select.addEventListener('focus', function () {
            if (typeof select.dataset.previousValue === 'undefined') {
              select.dataset.previousValue = select.value || '';
            }
            expandSelectLayout(select);
          });
          select.addEventListener('blur', function () {
            collapseSelectLayout(select);
          });
          select.addEventListener('change', function () {
            const previousValue = select.dataset.previousValue || '';
            const currentValue = select.value || '';
            collapseSelectLayout(select);
            syncAttributeChoiceOptions();
            persist();
            if (previousValue !== currentValue) {
              const button = buttonBySlotKey.get(select.dataset.slotKey || '') || null;
              appendCharacterChangelog(characterKey, {
                summary: 'Advancement updated',
                details: [
                  tierLabelForIndex(select.dataset.tierIndex || (button ? button.dataset.tierIndex : '0')) + ' // '
                  + (select.dataset.rowLabel || (button ? button.dataset.rowLabel : 'Advancement'))
                  + ' choice: '
                  + (previousValue || 'Unselected')
                  + ' → '
                  + (currentValue || 'Unselected'),
                ],
              });
            }
            select.dataset.previousValue = select.value || '';
          });
        });
        syncAttributeChoiceOptions();
        syncSummary();
      };
      const htmlRoot = document.documentElement;
      const clearRouteClasses = function (node) {
        node.classList.remove(
          "route-enter-desktop", "route-enter-characters", "route-enter-sheet", "route-enter-guide",
          "route-exit-desktop", "route-exit-characters", "route-exit-sheet", "route-exit-guide"
        );
      };
      const currentRouteKind = function () {
        return document.body.getAttribute("data-route-kind") || "desktop";
      };
      const routeKindForHref = function (href) {
        try {
          const url = new URL(href, window.location.origin);
          if (url.pathname === "/manual") {
            return "guide";
          }
          if (url.pathname === "/techniques") {
            return "guide";
          }
          if (url.pathname === "/directory") {
            if (url.searchParams.get("onboard")) {
              return "guide";
            }
            return url.searchParams.get("agent") ? "sheet" : "characters";
          }
          return "desktop";
        } catch (error) {
          return "desktop";
        }
      };
      const applyEnterKind = function (kind) {
        const className = "route-enter-" + kind;
        clearRouteClasses(document.body);
        clearRouteClasses(htmlRoot);
        document.body.classList.add(className);
        htmlRoot.classList.add(className);
        window.setTimeout(function () {
          document.body.classList.remove(className);
          htmlRoot.classList.remove(className);
        }, 360);
      };
      const prefetchCache = window.__altimitPrefetchCache || (window.__altimitPrefetchCache = new Map());
      const prefetchInFlight = window.__altimitPrefetchInFlight || (window.__altimitPrefetchInFlight = new Map());
      const normalizeInternalHref = function (href) {
        try {
          const url = new URL(href, window.location.origin);
          if (url.origin !== window.location.origin) {
            return "";
          }
          return url.pathname + url.search;
        } catch (error) {
          return "";
        }
      };
      const parseRoutePayload = function (htmlText, fallbackKind) {
        const parser = new DOMParser();
        const parsed = parser.parseFromString(htmlText, 'text/html');
        const nextShell = parsed.querySelector('.shell-content');
        const nextBody = parsed.body;
        if (!nextShell || !nextBody) {
          throw new Error('Missing shell');
        }
        return {
          title: parsed.title || document.title,
          shellHtml: nextShell.innerHTML,
          routeKind: nextBody.getAttribute('data-route-kind') || fallbackKind,
        };
      };
      const prefetchRoute = function (href) {
        const normalizedHref = normalizeInternalHref(href);
        if (!normalizedHref) {
          return Promise.resolve(null);
        }
        if (prefetchCache.has(normalizedHref)) {
          return Promise.resolve(prefetchCache.get(normalizedHref));
        }
        if (prefetchInFlight.has(normalizedHref)) {
          return prefetchInFlight.get(normalizedHref);
        }
        const fallbackKind = routeKindForHref(normalizedHref);
        const request = fetch(normalizedHref, {
          method: 'GET',
          credentials: 'same-origin',
          headers: {
            'X-Requested-With': 'AltimitSoftNav'
          }
        }).then(function (response) {
          if (!response.ok) {
            throw new Error('Prefetch failed');
          }
          return response.text();
        }).then(function (htmlText) {
          const payload = parseRoutePayload(htmlText, fallbackKind);
          prefetchCache.set(normalizedHref, payload);
          return payload;
        }).catch(function () {
          return null;
        }).finally(function () {
          prefetchInFlight.delete(normalizedHref);
        });
        prefetchInFlight.set(normalizedHref, request);
        return request;
      };
      const warmVisibleRoutes = function (scope) {
        const rootScope = scope || document;
        const hrefs = Array.from(rootScope.querySelectorAll("a[href^='/']"))
          .map(function (link) { return normalizeInternalHref(link.getAttribute('href') || ""); })
          .filter(function (href) {
            return href && !href.startsWith('/auth/') && href !== (window.location.pathname + window.location.search) && href !== window.location.pathname;
          });
        const uniqueHrefs = Array.from(new Set(['/directory'].concat(hrefs)));
        const prefetchLimit = window.location.pathname === '/techniques' ? uniqueHrefs.length : 8;
        uniqueHrefs.slice(0, prefetchLimit).forEach(function (href, index) {
          window.setTimeout(function () {
            prefetchRoute(href);
          }, 40 + index * 90);
        });
      };
      const initDirectoryBrowser = function (scope) {
        const rootScope = scope || document;
        rootScope.querySelectorAll('[data-directory-browser]').forEach(function (browser) {
          if (browser.dataset.directoryBound === 'true') {
            return;
          }
          browser.dataset.directoryBound = 'true';
          const cards = Array.from(browser.querySelectorAll('[data-directory-item="true"]'));
          const pagination = browser.querySelector('[data-directory-pagination]');
          const searchOpen = browser.querySelector('[data-directory-search-open]');
          const searchOverlay = browser.querySelector('[data-directory-search-overlay]');
          const searchClose = browser.querySelector('[data-directory-search-close]');
          const searchInput = browser.querySelector('[data-directory-search-input]');
          const searchMeta = browser.querySelector('[data-directory-search-meta]');
          const emptyState = browser.querySelector('[data-directory-empty]');
          const pageSize = 10;
          let currentPage = 1;
          let filterTerm = '';
          const warmVisibleCharacterLinks = function (pageCards) {
            Array.from(pageCards || []).forEach(function (card, index) {
              const link = card.querySelector("a[href^='/']");
              const href = link ? (link.getAttribute('href') || '') : '';
              if (!href || href.startsWith('/auth/')) {
                return;
              }
              if (index === 0) {
                prefetchRoute(href);
                return;
              }
              window.setTimeout(function () {
                prefetchRoute(href);
              }, 10 + index * 22);
            });
          };
          const getFilteredCards = function () {
            const term = filterTerm.trim().toLowerCase();
            if (!term) {
              return cards;
            }
            return cards.filter(function (card) {
              const name = (card.getAttribute('data-directory-name') || '').toLowerCase();
              const handler = (card.getAttribute('data-directory-handler') || '').toLowerCase();
              return name.includes(term) || handler.includes(term);
            });
          };
          const renderPagination = function (totalPages) {
            if (!pagination) {
              return;
            }
            if (totalPages <= 1) {
              pagination.innerHTML = '';
              return;
            }
            const buttons = [];
            buttons.push('<button class="directory-page-button" type="button" data-page-nav="prev"' + (currentPage <= 1 ? ' disabled' : '') + '>Prev</button>');
            for (let page = 1; page <= totalPages; page += 1) {
              buttons.push('<button class="directory-page-button' + (page === currentPage ? ' active' : '') + '" type="button" data-page-number="' + page + '">' + page + '</button>');
            }
            buttons.push('<button class="directory-page-button" type="button" data-page-nav="next"' + (currentPage >= totalPages ? ' disabled' : '') + '>Next</button>');
            pagination.innerHTML = buttons.join('');
            pagination.querySelectorAll('[data-page-number]').forEach(function (button) {
              button.addEventListener('click', function () {
                currentPage = parseInt(button.getAttribute('data-page-number') || '1', 10) || 1;
                render();
              });
            });
            pagination.querySelectorAll('[data-page-nav]').forEach(function (button) {
              button.addEventListener('click', function () {
                const direction = button.getAttribute('data-page-nav');
                if (direction === 'prev' && currentPage > 1) {
                  currentPage -= 1;
                }
                if (direction === 'next' && currentPage < totalPages) {
                  currentPage += 1;
                }
                render();
              });
            });
          };
          const render = function () {
            const filteredCards = getFilteredCards();
            const totalPages = Math.max(1, Math.ceil(filteredCards.length / pageSize));
            if (currentPage > totalPages) {
              currentPage = totalPages;
            }
            const startIndex = (currentPage - 1) * pageSize;
            const pageCards = new Set(filteredCards.slice(startIndex, startIndex + pageSize));
            cards.forEach(function (card) {
              card.style.display = pageCards.has(card) ? '' : 'none';
            });
            if (emptyState) {
              emptyState.classList.toggle('visible', filteredCards.length === 0);
            }
            if (searchMeta) {
              searchMeta.textContent = filteredCards.length === 0
                ? 'No matching records.'
                : ('Showing ' + (startIndex + 1) + '–' + Math.min(startIndex + pageSize, filteredCards.length) + ' of ' + filteredCards.length + ' records.');
            }
            renderPagination(totalPages);
            warmVisibleCharacterLinks(pageCards);
          };
          const openSearch = function () {
            if (!searchOverlay) {
              return;
            }
            searchOverlay.classList.add('open');
            if (searchOpen) {
              searchOpen.classList.add('active');
            }
            window.setTimeout(function () {
              if (searchInput) {
                searchInput.focus();
                searchInput.select();
              }
            }, 20);
          };
          const closeSearch = function () {
            if (!searchOverlay) {
              return;
            }
            searchOverlay.classList.remove('open');
            if (searchOpen) {
              searchOpen.classList.remove('active');
            }
          };
          if (searchOpen) {
            searchOpen.addEventListener('click', openSearch);
          }
          if (searchClose) {
            searchClose.addEventListener('click', closeSearch);
          }
          if (searchOverlay) {
            searchOverlay.addEventListener('click', function (event) {
              if (event.target === searchOverlay) {
                closeSearch();
              }
            });
          }
          if (searchInput) {
            searchInput.addEventListener('input', function () {
              filterTerm = searchInput.value || '';
              currentPage = 1;
              render();
            });
            searchInput.addEventListener('keydown', function (event) {
              if (event.key === 'Enter') {
                event.preventDefault();
                closeSearch();
                return;
              }
              if (event.key === 'Escape') {
                closeSearch();
              }
            });
          }
          render();
        });
      };
      const initTechniqueArchiveShell = function (scope) {
        const rootScope = scope || document;
        if (!window.__altimitTechniqueArchiveControllers) {
          window.__altimitTechniqueArchiveControllers = {};
        }
        if (!window.__altimitTechniqueArchiveTrigger) {
          window.__altimitTechniqueArchiveTrigger = function (node) {
            const shell = node && node.closest ? node.closest('[data-technique-archive-shell]') : null;
            const shellId = shell ? String(shell.getAttribute('data-technique-archive-shell-id') || '').trim() : '';
            const controller = shellId ? window.__altimitTechniqueArchiveControllers[shellId] : null;
            if (!controller) {
              return true;
            }
            const archetype = String(node.getAttribute('data-archive-archetype') || '').trim();
            const technique = String(node.getAttribute('data-archive-technique') || '').trim();
            if (archetype) {
              controller.selectArchetype(archetype);
              return false;
            }
            if (technique) {
              controller.selectTechnique(technique);
              return false;
            }
            return true;
          };
        }
        rootScope.querySelectorAll('[data-technique-archive-shell]').forEach(function (shell) {
          if (shell.dataset.archiveBound === 'true') {
            return;
          }
          shell.dataset.archiveBound = 'true';
          if (!shell.getAttribute('data-technique-archive-shell-id')) {
            shell.setAttribute('data-technique-archive-shell-id', 'archive-' + Math.random().toString(36).slice(2, 10));
          }
          const shellId = String(shell.getAttribute('data-technique-archive-shell-id') || '').trim();
          const stateNode = shell.querySelector('[data-technique-archive-state]');
          if (!stateNode) {
            return;
          }
          let archiveState = null;
          try {
            archiveState = JSON.parse(stateNode.textContent || '{}') || {};
          } catch (error) {
            archiveState = null;
          }
          if (!archiveState) {
            return;
          }
          const archetypes = Array.isArray(archiveState.archetypes) ? archiveState.archetypes.slice() : [];
          const entries = Array.isArray(archiveState.entries) ? archiveState.entries.slice() : [];
          const archetypeHost = shell.querySelector('[data-technique-archive-archetypes]');
          const detailHost = shell.querySelector('[data-technique-archive-detail]');
          const titleHost = shell.querySelector('[data-technique-archive-title]');
          const groupsHost = shell.querySelector('[data-technique-archive-groups]');
          const searchInput = shell.querySelector('[data-technique-archive-search]');
          const entryMap = new Map();
          const selectedByArchetype = {};
          entries.forEach(function (entry) {
            const key = String(entry && entry.name || '').trim().toLowerCase();
            if (key) {
              entryMap.set(key, entry);
            }
          });
          let currentArchetype = String(archiveState.selected_archetype || archetypes[0] || '').trim();
          let currentTechnique = String(archiveState.selected_technique || '').trim();
          const escapeLocal = escapeHtml;
          const groupedEntriesFor = function (archetype) {
            const filtered = entries.filter(function (entry) {
              return String(entry && entry.archetype || '').trim() === archetype;
            });
            const groups = new Map();
            filtered.forEach(function (entry) {
              const rank = Math.max(1, Math.min(3, parseInt(entry && entry.complexity_rank || 1, 10) || 1));
              const label = '✪'.repeat(rank) + ' Complexity';
              if (!groups.has(label)) {
                groups.set(label, []);
              }
              groups.get(label).push(entry);
            });
            return groups;
          };
          const placeholderEntry = function (archetype) {
            return {
              name: 'No Techniques Indexed',
              archetype: archetype || 'Technique Archive',
              keywords: '',
              clock_seg: '',
              levels: [
                { label: 'Level I', name: 'No Entry', description: 'No techniques were available for the selected archetype.' },
                { label: 'Level II', name: 'No Entry', description: 'No techniques were available for the selected archetype.' },
                { label: 'Level III', name: 'No Entry', description: 'No techniques were available for the selected archetype.' },
              ],
            };
          };
          const resolveSelectedEntry = function () {
            const filtered = entries.filter(function (entry) {
              return String(entry && entry.archetype || '').trim() === currentArchetype;
            });
            const remembered = selectedByArchetype[String(currentArchetype || '').toLowerCase()] || '';
            const preferredName = String(currentTechnique || remembered || '').trim().toLowerCase();
            let selected = preferredName ? filtered.find(function (entry) {
              return String(entry && entry.name || '').trim().toLowerCase() === preferredName;
            }) : null;
            if (!selected) {
              selected = filtered[0] || null;
            }
            if (selected) {
              currentTechnique = String(selected.name || '').trim();
              selectedByArchetype[String(currentArchetype || '').toLowerCase()] = currentTechnique;
              return selected;
            }
            currentTechnique = '';
            return placeholderEntry(currentArchetype);
          };
          const detailHtmlFor = function (entry) {
            const levels = Array.isArray(entry && entry.levels) ? entry.levels : [];
            const levelCards = levels.map(function (level) {
              return '<div class="archive-level-card">'
                + '<div class="archive-level-kicker">' + escapeLocal(String(level && level.label || '').trim()) + '</div>'
                + '<div class="archive-level-name">' + escapeLocal(String(level && level.name || '').trim()) + '</div>'
                + '<p class="manual-prose">' + escapeLocal(String(level && level.description || '').trim()) + '</p>'
                + '</div>';
            }).join('');
            const keywords = String(entry && entry.keywords || '').trim();
            const clockSeg = String(entry && entry.clock_seg || '').trim();
            return '<section class="panel"><div class="panel-inner">'
              + '<div class="archive-detail-shell">'
              + '<div class="archive-detail-header">'
              + '<div class="eyebrow">Technique Archive // Full Record</div>'
              + '<h1 class="archive-detail-title">' + escapeLocal(String(entry && entry.name || '').trim()) + '</h1>'
              + '<div class="archive-detail-meta">'
              + '<span class="tech-archetype-pill">' + escapeLocal(String(entry && entry.archetype || '').trim() || 'Technique') + '</span>'
              + (keywords ? '<span class="tech-keywords">// ' + escapeLocal(keywords) + '</span>' : '')
              + (clockSeg ? '<span class="mini-tag">Clock Seg ' + escapeLocal(clockSeg) + '</span>' : '')
              + '</div></div>'
              + '<div class="archive-detail-levels">' + levelCards + '</div>'
              + '</div></div></section>';
          };
          const updateUrl = function () {
            try {
              const url = new URL(window.location.href);
              url.pathname = '/techniques';
              if (currentArchetype) {
                url.searchParams.set('archetype', currentArchetype);
              } else {
                url.searchParams.delete('archetype');
              }
              if (currentTechnique) {
                url.searchParams.set('technique', currentTechnique);
              } else {
                url.searchParams.delete('technique');
              }
              window.history.replaceState(window.history.state, '', url.pathname + url.search);
            } catch (error) {}
          };
          const render = function () {
            const activeEntry = resolveSelectedEntry();
            if (archetypeHost) {
              archetypeHost.innerHTML = archetypes.map(function (label) {
                const count = entries.filter(function (entry) {
                  return String(entry && entry.archetype || '').trim() === label;
                }).length;
                return '<a class="archive-archetype-button' + (label === currentArchetype ? ' active' : '') + '" href="/techniques?archetype=' + encodeURIComponent(label) + '" data-technique-archive-swap="true" data-archive-archetype="' + escapeLocal(label) + '" onclick="return window.__altimitTechniqueArchiveTrigger ? window.__altimitTechniqueArchiveTrigger(this) : true;">'
                  + '<div class="archive-archetype-name">' + escapeLocal(label) + '</div>'
                  + '<div class="archive-archetype-meta">' + escapeLocal(String(count)) + ' techniques indexed</div>'
                  + '</a>';
              }).join('') || '<div class="manual-prose">No archetype references are currently loaded.</div>';
            }
            if (titleHost) {
              titleHost.textContent = currentArchetype || 'Technique Index';
            }
            if (groupsHost) {
              const groups = groupedEntriesFor(currentArchetype);
              if (!groups.size) {
                groupsHost.innerHTML = '<p class="manual-prose">No techniques were available for the selected archetype.</p>';
              } else {
                groupsHost.innerHTML = Array.from(groups.entries()).map(function (pair) {
                  const groupLabel = pair[0];
                  const groupEntries = pair[1];
                  return '<div class="archive-tech-group">'
                    + '<div class="archive-tech-group-label">' + escapeLocal(groupLabel) + '</div>'
                    + '<div class="archive-tech-grid">'
                    + groupEntries.map(function (entry) {
                      const name = String(entry && entry.name || '').trim();
                      const keywords = String(entry && entry.keywords || '').trim();
                      return '<a class="archive-tech-button' + (name === currentTechnique ? ' active' : '') + '" href="/techniques?archetype=' + encodeURIComponent(currentArchetype) + '&technique=' + encodeURIComponent(name) + '" data-technique-archive-swap="true" data-archive-technique="' + escapeLocal(name) + '" onclick="return window.__altimitTechniqueArchiveTrigger ? window.__altimitTechniqueArchiveTrigger(this) : true;">'
                        + '<div class="archive-tech-button-name">' + escapeLocal(name) + '</div>'
                        + '<div class="archive-tech-button-meta">' + (keywords ? '<span class="tech-keywords">// ' + escapeLocal(keywords) + '</span>' : '') + '</div>'
                        + '</a>';
                    }).join('')
                    + '</div></div>';
                }).join('');
              }
              const term = String(searchInput && searchInput.value || '').trim().toLowerCase();
              Array.from(groupsHost.querySelectorAll('.archive-tech-group')).forEach(function (groupNode) {
                let visibleCount = 0;
                groupNode.querySelectorAll('.archive-tech-button').forEach(function (button) {
                  const text = String(button.textContent || '').toLowerCase();
                  const visible = !term || text.indexOf(term) >= 0;
                  button.style.display = visible ? '' : 'none';
                  if (visible) {
                    visibleCount += 1;
                  }
                });
                groupNode.style.display = visibleCount ? '' : 'none';
              });
            }
            if (detailHost) {
              detailHost.innerHTML = detailHtmlFor(activeEntry);
            }
            updateUrl();
          };
          window.__altimitTechniqueArchiveControllers[shellId] = {
            selectArchetype: function (nextArchetype) {
              if (!nextArchetype || nextArchetype === currentArchetype) {
                return;
              }
              currentArchetype = nextArchetype;
              currentTechnique = selectedByArchetype[String(currentArchetype).toLowerCase()] || '';
              render();
            },
            selectTechnique: function (nextTechnique) {
              if (!nextTechnique || nextTechnique === currentTechnique) {
                return;
              }
              currentTechnique = nextTechnique;
              selectedByArchetype[String(currentArchetype).toLowerCase()] = currentTechnique;
              render();
            },
          };
          if (archetypeHost) {
            archetypeHost.addEventListener('click', function (event) {
              const button = event.target.closest('[data-archive-archetype]');
              if (!button) {
                return;
              }
              const nextArchetype = String(button.getAttribute('data-archive-archetype') || '').trim();
              if (!nextArchetype || nextArchetype === currentArchetype) {
                return;
              }
              currentArchetype = nextArchetype;
              currentTechnique = selectedByArchetype[String(currentArchetype).toLowerCase()] || '';
              render();
            });
          }
          if (groupsHost) {
            groupsHost.addEventListener('click', function (event) {
              const button = event.target.closest('[data-archive-technique]');
              if (!button) {
                return;
              }
              const nextTechnique = String(button.getAttribute('data-archive-technique') || '').trim();
              if (!nextTechnique || nextTechnique === currentTechnique) {
                return;
              }
              currentTechnique = nextTechnique;
              selectedByArchetype[String(currentArchetype).toLowerCase()] = currentTechnique;
              render();
            });
          }
          if (searchInput) {
            searchInput.addEventListener('input', function () {
              render();
            });
          }
          render();
        });
      };
      const initNpcManualShell = function (scope) {
        const rootScope = scope || document;
        if (!window.__altimitNpcManualControllers) {
          window.__altimitNpcManualControllers = {};
        }
        if (!window.__altimitNpcManualTrigger) {
          window.__altimitNpcManualTrigger = function (node) {
            const shell = node && node.closest ? node.closest('[data-npc-manual-shell]') : null;
            const shellId = shell ? String(shell.getAttribute('data-npc-manual-shell-id') || '').trim() : '';
            const controller = shellId ? window.__altimitNpcManualControllers[shellId] : null;
            if (!controller) {
              return true;
            }
            const group = String(node.getAttribute('data-npc-manual-group') || '').trim();
            const entry = String(node.getAttribute('data-npc-manual-entry') || '').trim();
            if (group) {
              controller.selectGroup(group);
              return false;
            }
            if (entry) {
              controller.selectEntry(entry);
              return false;
            }
            return true;
          };
        }
        rootScope.querySelectorAll('[data-npc-manual-shell]').forEach(function (shell) {
          if (shell.dataset.npcManualBound === 'true') {
            return;
          }
          shell.dataset.npcManualBound = 'true';
          if (!shell.getAttribute('data-npc-manual-shell-id')) {
            shell.setAttribute('data-npc-manual-shell-id', 'npc-manual-' + Math.random().toString(36).slice(2, 10));
          }
          const shellId = String(shell.getAttribute('data-npc-manual-shell-id') || '').trim();
          const stateNode = shell.querySelector('[data-npc-manual-state]');
          if (!stateNode) {
            return;
          }
          let manualState = null;
          try {
            manualState = JSON.parse(stateNode.textContent || '{}') || {};
          } catch (error) {
            manualState = null;
          }
          if (!manualState) {
            return;
          }
          const groups = Array.isArray(manualState.groups) ? manualState.groups.slice() : [];
          const groupMap = new Map();
          const selectedByGroup = {};
          groups.forEach(function (group) {
            const key = String(group && group.key || '').trim();
            if (key) {
              groupMap.set(key, group);
            }
          });
          const groupHost = shell.querySelector('[data-npc-manual-groups]');
          const detailHost = shell.querySelector('[data-npc-manual-detail]');
          const titleHost = shell.querySelector('[data-npc-manual-title]');
          const descriptionHost = shell.querySelector('[data-npc-manual-description]');
          const entriesHost = shell.querySelector('[data-npc-manual-entries]');
          const searchInput = shell.querySelector('[data-npc-manual-search]');
          let currentGroup = String(manualState.selected_group || (groups[0] && groups[0].key) || '').trim();
          let currentEntry = String(manualState.selected_entry || '').trim();
          const escapeLocal = escapeHtml;
          const activeGroupRecord = function () {
            return groupMap.get(currentGroup) || groups[0] || { key: '', label: 'NPC Field Journal', description: '', entries: [] };
          };
          const entriesForGroup = function () {
            return Array.isArray(activeGroupRecord().entries) ? activeGroupRecord().entries.slice() : [];
          };
          const resolveSelectedEntry = function () {
            const entries = entriesForGroup();
            const remembered = selectedByGroup[String(currentGroup || '').toLowerCase()] || '';
            const preferredName = String(currentEntry || remembered || '').trim().toLowerCase();
            let selected = preferredName ? entries.find(function (entry) {
              return String(entry && entry.name || '').trim().toLowerCase() === preferredName;
            }) : null;
            if (!selected) {
              selected = entries[0] || null;
            }
            if (selected) {
              currentEntry = String(selected.name || '').trim();
              selectedByGroup[String(currentGroup || '').toLowerCase()] = currentEntry;
              return selected;
            }
            currentEntry = '';
            return null;
          };
          const detailHtmlFor = function (group, entry) {
            const npcDisplayText = function (value) {
              const text = String(value || '').trim();
              if (text.toLowerCase() === 'dps') {
                return 'DPS';
              }
              return text;
            };
            if (!entry) {
              return '<section class="panel"><div class="panel-inner"><div class="eyebrow">Field Journal // Active Record</div><h1 class="detail-title" style="font-size:clamp(30px,4vw,48px);">' + escapeLocal(String(group && group.label || 'NPC Field Journal').trim() || 'NPC Field Journal') + '</h1><p class="manual-prose">No entry is currently available for the selected group.</p></div></section>';
            }
            const sourcePage = parseInt(entry && entry.source_page || 0, 10) || 0;
            const detailRows = Array.isArray(entry && entry.detail_rows) ? entry.detail_rows.filter(function (row) {
              return String(row && row.value || '').trim();
            }) : [];
            const detailRowsHtml = detailRows.map(function (row) {
              return '<div class="info-card"><div class="label">' + escapeLocal(String(row && row.label || '').trim()) + '</div><div class="value">' + escapeLocal(npcDisplayText(String(row && row.value || '').trim())) + '</div></div>';
            }).join('');
            const subsections = Array.isArray(entry && entry.subsections) ? entry.subsections.filter(function (row) {
              return String(row && row.body || '').trim();
            }) : [];
            const sectionKind = function (title) {
              const lowered = String(title || '').trim().toLowerCase();
              if (lowered.indexOf('passive') >= 0) {
                return 'Passive';
              }
              if (lowered.indexOf('attack') >= 0) {
                return 'Attack';
              }
              if (lowered.indexOf('ace') >= 0) {
                return 'Ace';
              }
              if (lowered.indexOf('defense reaction') >= 0) {
                return 'Defense';
              }
              if (lowered.indexOf('start of turn') >= 0) {
                return 'Turn';
              }
              if (lowered.indexOf('phase change') >= 0) {
                return 'Phase';
              }
              if (lowered.indexOf('npc effect') >= 0) {
                return 'Effect';
              }
              if (lowered.indexOf('action') >= 0) {
                return 'Action';
              }
              return 'Detail';
            };
            const subsectionHtml = subsections.map(function (row) {
              return '<section class="npc-record-section-card">'
                + '<span class="mini-tag npc-record-section-kind">' + escapeLocal(sectionKind(String(row && row.title || '').trim())) + '</span>'
                + '<div class="npc-record-section-title">' + escapeLocal(String(row && row.title || '').trim() || 'Detail') + '</div>'
                + '<div class="npc-record-section-copy">' + escapeLocal(String(row && row.body || '').trim()) + '</div>'
                + '</section>';
            }).join('');
            return '<section class="panel"><div class="panel-inner">'
              + '<div class="section-title-row nowrap" style="margin:0 0 10px;"><div class="eyebrow">Field Journal // Active Record</div><div class="mini-tags">' + (sourcePage ? '<span class="mini-tag">p. ' + escapeLocal(String(sourcePage)) + '</span>' : '') + '</div></div>'
              + '<h1 class="detail-title" style="font-size:clamp(30px,4vw,48px);">' + escapeLocal(String(entry && entry.name || '').trim() || 'NPC Field Journal') + '</h1>'
              + '<p class="manual-prose">' + escapeLocal(String(entry && entry.summary || '').trim() || 'No summary was recorded for this entry yet.') + '</p>'
              + '<div class="npc-manual-detail-grid">' + detailRowsHtml + '</div>'
              + '</div></section>'
              + '<div class="npc-manual-detail-sections">' + subsectionHtml + '</div>';
          };
          const updateUrl = function () {
            try {
              const url = new URL(window.location.href);
              url.pathname = '/npc-journal';
              if (currentGroup) {
                url.searchParams.set('group', currentGroup);
              } else {
                url.searchParams.delete('group');
              }
              if (currentEntry) {
                url.searchParams.set('entry', currentEntry);
              } else {
                url.searchParams.delete('entry');
              }
              window.history.replaceState(window.history.state, '', url.pathname + url.search);
            } catch (error) {}
          };
          const render = function () {
            const group = activeGroupRecord();
            const entry = resolveSelectedEntry();
            if (groupHost) {
              groupHost.innerHTML = groups.map(function (item) {
                const key = String(item && item.key || '').trim();
                const count = Array.isArray(item && item.entries) ? item.entries.length : 0;
                return '<a class="archive-archetype-button' + (key === currentGroup ? ' active' : '') + '" href="/npc-journal?group=' + encodeURIComponent(key) + '" data-npc-manual-swap="true" data-npc-manual-group="' + escapeLocal(key) + '" onclick="return window.__altimitNpcManualTrigger ? window.__altimitNpcManualTrigger(this) : true;">'
                  + '<div class="archive-archetype-name">' + escapeLocal(String(item && item.label || '').trim()) + '</div>'
                  + '<div class="archive-archetype-meta">Classification // ' + escapeLocal(String(count)) + ' records indexed</div>'
                  + '</a>';
              }).join('') || '<div class="manual-prose">No NPC rule groups are currently loaded.</div>';
            }
            if (titleHost) {
              titleHost.textContent = String(group && group.label || '').trim() || 'NPC Field Journal';
            }
            if (descriptionHost) {
              descriptionHost.textContent = String(group && group.description || '').trim() || 'Encounter rule references are indexed here for fast browsing.';
            }
            if (entriesHost) {
              const rows = entriesForGroup();
              if (!rows.length) {
                entriesHost.innerHTML = '<p class="manual-prose">No entries were available for the selected NPC rules group.</p>';
              } else if (currentGroup === 'npc-types') {
                const grouped = new Map();
                rows.forEach(function (item) {
                  const roleLabel = npcDisplayText(String(item && item.meta || '').trim()) || 'Type';
                  if (!grouped.has(roleLabel)) {
                    grouped.set(roleLabel, []);
                  }
                  grouped.get(roleLabel).push(item);
                });
                const orderedLabels = Array.from(grouped.keys()).sort(function (left, right) {
                  return String(left).localeCompare(String(right));
                });
                entriesHost.innerHTML = '<div class="npc-manual-entry-groups">' + orderedLabels.map(function (roleLabel) {
                  const items = (grouped.get(roleLabel) || []).slice().sort(function (left, right) {
                    return String(left && left.name || '').localeCompare(String(right && right.name || ''));
                  });
                  const isOpen = items.some(function (item) {
                    return String(item && item.name || '').trim() === currentEntry;
                  });
                  return '<details class="npc-manual-entry-group"' + (isOpen ? ' open' : '') + '>'
                    + '<summary><div class="npc-manual-entry-group-label">' + escapeLocal(roleLabel) + '</div><div class="npc-manual-entry-group-count">' + escapeLocal(String(items.length)) + ' indexed</div></summary>'
                    + '<div class="archive-tech-grid">'
                    + items.map(function (item) {
                      const name = String(item && item.name || '').trim();
                      return '<a class="archive-tech-button' + (name === currentEntry ? ' active' : '') + '" href="/npc-journal?group=' + encodeURIComponent(currentGroup) + '&entry=' + encodeURIComponent(name) + '" data-npc-manual-swap="true" data-npc-manual-entry="' + escapeLocal(name) + '" onclick="return window.__altimitNpcManualTrigger ? window.__altimitNpcManualTrigger(this) : true;">'
                        + '<div class="archive-tech-button-name">' + escapeLocal(name) + '</div>'
                        + '<div class="archive-tech-button-copy">' + escapeLocal(String(item && item.summary || '').trim() || 'No summary was recorded for this entry yet.') + '</div>'
                        + '</a>';
                    }).join('')
                    + '</div></details>';
                }).join('') + '</div>';
              } else {
                entriesHost.innerHTML = '<div class="archive-tech-grid">' + rows.map(function (item) {
                  const name = String(item && item.name || '').trim();
                  return '<a class="archive-tech-button' + (name === currentEntry ? ' active' : '') + '" href="/npc-journal?group=' + encodeURIComponent(currentGroup) + '&entry=' + encodeURIComponent(name) + '" data-npc-manual-swap="true" data-npc-manual-entry="' + escapeLocal(name) + '" onclick="return window.__altimitNpcManualTrigger ? window.__altimitNpcManualTrigger(this) : true;">'
                    + '<div class="archive-tech-button-name">' + escapeLocal(name) + '</div>'
                    + '<div class="archive-tech-button-meta">' + escapeLocal(npcDisplayText(String(item && item.meta || '').trim())) + '</div>'
                    + '<div class="archive-tech-button-copy">' + escapeLocal(String(item && item.summary || '').trim() || 'No summary was recorded for this entry yet.') + '</div>'
                    + '</a>';
                }).join('') + '</div>';
              }
              const term = String(searchInput && searchInput.value || '').trim().toLowerCase();
              const groups = Array.from(entriesHost.querySelectorAll('.npc-manual-entry-group, .archive-tech-grid'));
              groups.forEach(function (groupNode) {
                let visibleCount = 0;
                groupNode.querySelectorAll('.archive-tech-button').forEach(function (button) {
                  const text = String(button.textContent || '').toLowerCase();
                  const visible = !term || text.indexOf(term) >= 0;
                  button.style.display = visible ? '' : 'none';
                  if (visible) {
                    visibleCount += 1;
                  }
                });
                if (groupNode.classList.contains('npc-manual-entry-group')) {
                  groupNode.style.display = visibleCount ? '' : 'none';
                  if (term) {
                    groupNode.open = visibleCount > 0;
                  }
                }
              });
            }
            if (detailHost) {
              detailHost.innerHTML = detailHtmlFor(group, entry);
            }
            updateUrl();
          };
          window.__altimitNpcManualControllers[shellId] = {
            selectGroup: function (nextGroup) {
              if (!nextGroup || nextGroup === currentGroup) {
                return;
              }
              currentGroup = nextGroup;
              currentEntry = selectedByGroup[String(currentGroup).toLowerCase()] || '';
              render();
            },
            selectEntry: function (nextEntry) {
              if (!nextEntry || nextEntry === currentEntry) {
                return;
              }
              currentEntry = nextEntry;
              selectedByGroup[String(currentGroup).toLowerCase()] = currentEntry;
              render();
            },
          };
          if (groupHost) {
            groupHost.addEventListener('click', function (event) {
              const button = event.target.closest('[data-npc-manual-group]');
              if (!button) {
                return;
              }
              const nextGroup = String(button.getAttribute('data-npc-manual-group') || '').trim();
              if (!nextGroup || nextGroup === currentGroup) {
                return;
              }
              currentGroup = nextGroup;
              currentEntry = selectedByGroup[String(currentGroup).toLowerCase()] || '';
              render();
            });
          }
          if (entriesHost) {
            entriesHost.addEventListener('click', function (event) {
              const button = event.target.closest('[data-npc-manual-entry]');
              if (!button) {
                return;
              }
              const nextEntry = String(button.getAttribute('data-npc-manual-entry') || '').trim();
              if (!nextEntry || nextEntry === currentEntry) {
                return;
              }
              currentEntry = nextEntry;
              selectedByGroup[String(currentGroup).toLowerCase()] = currentEntry;
              render();
            });
          }
          if (searchInput) {
            searchInput.addEventListener('input', function () {
              render();
            });
          }
          render();
        });
      };
      const primeShellImages = function (scope) {
        const images = Array.from((scope || document).querySelectorAll('img')).slice(0, 10);
        if (!images.length) {
          return Promise.resolve();
        }
        return Promise.all(images.map(function (img) {
          img.loading = 'eager';
          if (img.complete) {
            return Promise.resolve();
          }
          return new Promise(function (resolve) {
            const done = function () {
              resolve();
            };
            img.addEventListener('load', done, { once: true });
            img.addEventListener('error', done, { once: true });
            window.setTimeout(done, 220);
          });
        }));
      };
      const installPageBindings = function (scope) {
        const rootScope = scope || document;
        const defer = function (callback, timeout) {
          if (window.requestIdleCallback) {
            window.requestIdleCallback(function () {
              callback();
            }, { timeout: timeout || 300 });
            return;
          }
          window.setTimeout(callback, Math.min(timeout || 300, 120));
        };
        rootScope.querySelectorAll('.tooltip-anchor').forEach(function (anchor) {
          if (anchor.dataset.tooltipBound === 'true') {
            return;
          }
          anchor.dataset.tooltipBound = 'true';
          anchor.addEventListener('mouseenter', function () { queueTooltip(anchor); });
          anchor.addEventListener('mouseleave', hideTooltip);
          anchor.addEventListener('focusin', function () { showTooltip(anchor); });
          anchor.addEventListener('focusout', hideTooltip);
        });
        rootScope.querySelectorAll('[data-ability-details-trigger]').forEach(function (trigger) {
          if (trigger.dataset.abilityDetailsBound === 'true') {
            return;
          }
          trigger.dataset.abilityDetailsBound = 'true';
          trigger.addEventListener('click', function () {
            const abilityCard = trigger.closest('.ability-card');
            const payload = abilityCard ? abilityCard.querySelector('.ability-details-payload') : null;
            const ownerShell = trigger.closest('[data-character-editor-shell]');
            const editable = !!(payload && String(payload.getAttribute('data-ability-details-editable') || '').trim().toLowerCase() === 'true');
            openAbilityDetails(payload ? payload.textContent.trim() : '', payload, ownerShell, editable);
          });
        });
        if (!rootScope.__recordEditorDelegatedBound) {
          rootScope.__recordEditorDelegatedBound = true;
          rootScope.addEventListener('click', function (event) {
            const button = event.target.closest('[data-record-editor-open]');
            if (!button) {
              return;
            }
            event.preventDefault();
            event.stopPropagation();
            if (typeof window.__altimitOpenRecordEditorFromButton === 'function') {
              window.__altimitOpenRecordEditorFromButton(button);
            }
          });
        }
        rootScope.querySelectorAll('[data-admin-toggle]').forEach(function (button) {
          if (button.dataset.adminToggleBound === 'true') {
            return;
          }
          button.dataset.adminToggleBound = 'true';
          button.addEventListener('click', function () {
            const shell = button.closest('.hub-admin-shell');
            const panel = shell ? shell.querySelector('[data-admin-panel]') : null;
            if (!panel) {
              return;
            }
            const willOpen = panel.hasAttribute('hidden');
            if (willOpen) {
              panel.removeAttribute('hidden');
            } else {
              panel.setAttribute('hidden', '');
            }
            button.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
          });
        });
        rootScope.querySelectorAll('.status-accordion').forEach(function (accordion) {
          if (accordion.dataset.statusAccordionBound === 'true') {
            return;
          }
          accordion.dataset.statusAccordionBound = 'true';
          const hint = accordion.querySelector('[data-status-accordion-hint]');
          const activeSummary = accordion.querySelector('[data-status-active-summary]');
          const activeStatusLabels = function () {
            return Array.from(accordion.querySelectorAll('.status-row input[type="checkbox"]:checked')).map(function (checkbox) {
              const row = checkbox.closest('.status-row');
              const labelNode = row ? row.querySelector('.status-label') : null;
              return String(labelNode && labelNode.textContent || '').trim();
            }).filter(Boolean);
          };
          const syncActiveStatusSummary = function () {
            if (!activeSummary) {
              return;
            }
            const labels = activeStatusLabels();
            if (accordion.hasAttribute('open') || !labels.length) {
              activeSummary.innerHTML = '';
              activeSummary.setAttribute('hidden', '');
              return;
            }
            activeSummary.innerHTML = labels.map(function (label) {
              return '<span class="status-active-chip">' + escapeHtml(label) + '</span>';
            }).join('');
            activeSummary.removeAttribute('hidden');
          };
          const syncStatusAccordionHint = function () {
            if (!hint) {
              return;
            }
            hint.textContent = accordion.hasAttribute('open') ? 'Click To Collapse' : 'Click To Expand';
            syncActiveStatusSummary();
          };
          syncStatusAccordionHint();
          accordion.addEventListener('toggle', syncStatusAccordionHint);
          accordion.querySelectorAll('.status-row input[type="checkbox"]').forEach(function (checkbox) {
            checkbox.addEventListener('change', syncActiveStatusSummary);
          });
        });
        rootScope.querySelectorAll("[data-tab-shell]").forEach(function (shell) {
          if (shell.dataset.tabsBound === 'true') {
            return;
          }
          shell.dataset.tabsBound = 'true';
          const buttons = shell.querySelectorAll("[data-tab-button]");
          const panels = shell.querySelectorAll("[data-tab-panel]");
          const activate = function (target, updateUrl) {
            const preservedScrollX = window.scrollX || window.pageXOffset || 0;
            const preservedScrollY = window.scrollY || window.pageYOffset || 0;
            for (const button of buttons) {
              const active = button.getAttribute("data-tab-button") === target;
              button.classList.toggle("active", active);
              button.setAttribute("aria-selected", active ? "true" : "false");
            }
            for (const panel of panels) {
              panel.classList.toggle("active", panel.getAttribute("data-tab-panel") === target);
            }
            if (updateUrl) {
              const activeButton = shell.querySelector('[data-tab-button="' + target + '"]');
                if (activeButton) {
                  const href = activeButton.getAttribute('data-tab-href') || activeButton.getAttribute('href') || '';
                  if (href) {
                    try {
                      window.history.replaceState(window.history.state, '', href);
                  } catch (error) {}
                }
              }
            }
            window.requestAnimationFrame(function () {
              window.scrollTo(preservedScrollX, preservedScrollY);
            if (target === 'unstructured') {
              syncUnstructuredFlows(shell);
            }
            if (target === 'structured') {
              shell.querySelectorAll('[data-structured-shell]').forEach(function (structuredShell) {
                try {
                  initStructuredStatShell(structuredShell);
                } catch (error) {
                  captureDebugError('tabActivate/initStructuredStatShell', error);
                }
              });
              syncStatusGridWidths(shell);
              syncStatusRowStates(shell);
            }
          });
          };
          for (const button of buttons) {
            button.addEventListener("click", function (event) {
              event.preventDefault();
              event.stopPropagation();
              activate(button.getAttribute("data-tab-button"), true);
            });
          }
          const activeButton = shell.querySelector("[data-tab-button].active");
          const defaultButton = shell.querySelector("[data-tab-button][data-default-tab='true']");
          const first = activeButton || defaultButton || buttons[0];
          if (first) {
            activate(first.getAttribute("data-tab-button"), false);
          }
        });
        rootScope.querySelectorAll('[data-advancement-shell]').forEach(function (shell) {
          if (shell.dataset.advancementBound === 'true') {
            return;
          }
          shell.dataset.advancementBound = 'true';
          initAdvancementShell(shell);
        });
        rootScope.querySelectorAll('[data-onboard-shell]').forEach(function (shell) {
          initOnboardShell(shell);
        });
        try {
          initTechniqueArchiveShell(rootScope);
        } catch (error) {
          captureDebugError('initTechniqueArchiveShell', error);
        }
        try {
          initNpcManualShell(rootScope);
        } catch (error) {
          captureDebugError('initNpcManualShell', error);
        }
        const characterEditorShells = Array.from(rootScope.querySelectorAll('[data-character-editor-shell]'));
        rootScope.querySelectorAll('.status-row input[type="checkbox"]').forEach(function (checkbox) {
          if (checkbox.dataset.statusBound === 'true') {
            return;
          }
          checkbox.dataset.statusBound = 'true';
          checkbox.addEventListener('change', function () {
            syncStatusRowStates(document);
            const characterShell = checkbox.closest('[data-character-editor-shell]');
            if (characterShell) {
              characterShell.querySelectorAll('[data-structured-shell]').forEach(function (structuredShell) {
                if (typeof structuredShell.__refreshStructuredDisplays === 'function') {
                  structuredShell.__refreshStructuredDisplays();
                }
              });
            }
          });
        });
        const structuredShells = Array.from(rootScope.querySelectorAll('[data-structured-shell]'));
        window.requestAnimationFrame(function () {
          syncUnstructuredFlows(rootScope);
          syncStatusGridWidths(rootScope);
          syncStatusRowStates(rootScope);
        });
        if (characterEditorShells.length) {
          characterEditorShells.forEach(function (shell) {
            try {
              initCharacterEditorShell(shell);
            } catch (error) {
              captureDebugError('initCharacterEditorShell', error);
            }
          });
        }
        rootScope.querySelectorAll("a[href^='/']").forEach(function (link) {
          if (link.dataset.prefetchBound === 'true') {
            return;
          }
          link.dataset.prefetchBound = 'true';
          const prefetch = function () {
            const href = link.getAttribute('href') || "";
            if (!href || href.startsWith('/auth/')) {
              return;
            }
            prefetchRoute(href);
          };
          link.addEventListener('mouseenter', prefetch, { passive: true });
          link.addEventListener('focus', prefetch, { passive: true });
          link.addEventListener('touchstart', prefetch, { passive: true, once: true });
        });
        initDirectoryBrowser(rootScope);
      };
      if (!window.__altimitResizeBound) {
        window.__altimitResizeBound = true;
        window.addEventListener("resize", function () {
          syncUnstructuredFlows(document);
          syncStatusGridWidths(document);
        });
      }
      try {
        installPageBindings(document);
      } catch (error) {
        captureDebugError('installPageBindings(document)', error);
      }
      if (!window.__altimitWarmRoutesScheduled) {
        window.__altimitWarmRoutesScheduled = true;
        const scheduleWarmRoutes = function () {
          warmVisibleRoutes(document);
          window.__altimitWarmRoutesScheduled = false;
        };
        if (window.requestIdleCallback) {
          window.requestIdleCallback(scheduleWarmRoutes, { timeout: 1200 });
        } else {
          window.setTimeout(scheduleWarmRoutes, 280);
        }
      }
      try {
        const pendingEnterKind = window.sessionStorage.getItem("page-route-enter-kind");
        if (pendingEnterKind) {
          if (pendingEnterKind === "sheet" && document.getElementById("selected-dossier-frame")) {
            window.scrollTo(0, 0);
          }
          applyEnterKind(pendingEnterKind);
          window.sessionStorage.removeItem("page-route-enter-kind");
        }
      } catch (error) {}
      const softNavigate = function (href, nextKind, options) {
        const navOptions = options || {};
        const normalizedHref = normalizeInternalHref(href) || href;
        return (prefetchCache.has(normalizedHref)
          ? Promise.resolve(prefetchCache.get(normalizedHref))
          : prefetchRoute(normalizedHref)
        ).then(function (payload) {
          if (!payload) {
            throw new Error('Navigation failed');
          }
          const shell = document.querySelector('.shell-content');
          if (!shell) {
            throw new Error('Missing current shell');
          }
          document.title = payload.title || document.title;
          shell.innerHTML = payload.shellHtml;
          document.body.setAttribute('data-route-kind', payload.routeKind || nextKind);
          history.pushState({}, '', href);
          applyTheme(window.localStorage.getItem(themeStorageKey) || body.getAttribute("data-theme") || "sign_vintage", false);
          applyLayout(window.localStorage.getItem(layoutStorageKey) || body.getAttribute("data-layout") || "standard_grid", false);
          hideTooltip();
          try {
            installPageBindings(document);
          } catch (error) {
            captureDebugError('softNavigate/installPageBindings(document)', error);
          }
          warmVisibleRoutes(document);
          if (document.body.getAttribute('data-route-kind') === 'sheet' && document.getElementById('selected-dossier-frame')) {
            window.scrollTo(0, 0);
          }
          if (!navOptions.skipEnter) {
            applyEnterKind(payload.routeKind || nextKind);
          }
          window.setTimeout(function () {
            primeShellImages(shell).catch(function () {});
          }, 0);
          return Promise.resolve();
        });
      };
      const runPageTransition = function (link, href) {
        const nextKind = routeKindForHref(href);
        const exitClassName = "route-exit-" + currentRouteKind();
        link.classList.add("transition-armed");
        clearRouteClasses(document.body);
        clearRouteClasses(htmlRoot);
        document.body.classList.add(exitClassName);
        htmlRoot.classList.add(exitClassName);
        try {
          window.sessionStorage.setItem("page-route-enter-kind", nextKind);
        } catch (error) {}
        window.setTimeout(function () {
          softNavigate(href, nextKind).catch(function () {
            window.location.href = href;
          });
        }, 180);
      };
      if (!window.__altimitNavBound) {
        window.__altimitNavBound = true;
        document.addEventListener('click', function (event) {
          if (event.defaultPrevented) {
            return;
          }
          const link = event.target.closest("a[href^='/']");
          if (!link) {
            return;
          }
          if (link.getAttribute("target") === "_blank" || link.hasAttribute('download')) {
            return;
          }
          const href = link.getAttribute('href');
          if (!href || href.startsWith('/auth/')) {
            return;
          }
          if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
            return;
          }
          const currentPath = window.location.pathname + window.location.search;
          if (href === currentPath || href === window.location.pathname) {
            return;
          }
          if (link.hasAttribute('data-tab-button') || link.closest('[data-tab-shell]')) {
            return;
          }
          if (
            link.hasAttribute('data-technique-archive-swap')
            && window.location.pathname === '/techniques'
          ) {
            event.preventDefault();
            softNavigate(href, routeKindForHref(href), { skipEnter: true }).catch(function () {
              window.location.href = href;
            });
            return;
          }
          if (
            link.hasAttribute('data-npc-manual-swap')
            && window.location.pathname === '/npc-journal'
          ) {
            event.preventDefault();
            softNavigate(href, routeKindForHref(href), { skipEnter: true }).catch(function () {
              window.location.href = href;
            });
            return;
          }
          event.preventDefault();
          runPageTransition(link, href);
        });
        window.addEventListener('popstate', function () {
          const href = window.location.pathname + window.location.search;
          const isNpcManual = (function () {
            try {
              const url = new URL(window.location.href);
              return url.pathname === '/npc-journal';
            } catch (error) {
              return false;
            }
          })();
          softNavigate(
            href,
            routeKindForHref(href),
            { skipEnter: window.location.pathname === '/techniques' || isNpcManual }
          ).catch(function () {
            window.location.reload();
          });
        });
      }
      try {
        const params = new URLSearchParams(window.location.search || '');
        const debugEditor = String(params.get('editor') || '').trim();
        if (debugEditor && typeof window.__altimitOpenRecordEditorFromButton === 'function') {
          const targetButton = document.querySelector('[data-record-editor-open="' + CSS.escape(debugEditor) + '"]');
          if (targetButton) {
            try {
              window.__altimitOpenRecordEditorFromButton(targetButton);
            } catch (error) {
              captureDebugError('debugEditorAutoOpen', error);
            }
          }
        }
      } catch (error) {}
    });
  