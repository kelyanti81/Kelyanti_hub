
(() => {
    "use strict";

    const CACHE_DURATION = 20000;
    const MAX_CACHE = 8;

    const cache = new Map();
    const pendingRequests = new Map();

    let navigationBusy = false;

    function getCached(url) {
        const item = cache.get(url);

        if (!item) return null;

        if (Date.now() - item.time > CACHE_DURATION) {
            cache.delete(url);
            return null;
        }

        // L'accès récent remet la page en fin de cache.
        cache.delete(url);
        cache.set(url, item);

        return item.html;
    }

    function saveCache(url, html) {
        cache.delete(url);

        cache.set(url, {
            html,
            time: Date.now()
        });

        while (cache.size > MAX_CACHE) {
            const oldest = cache.keys().next().value;
            cache.delete(oldest);
        }
    }

    function isAllowedLink(link) {
        if (!link || !link.href) return false;

        if (
            link.target ||
            link.hasAttribute("download") ||
            link.dataset.noSpa === "true"
        ) {
            return false;
        }

        let url;

        try {
            url = new URL(link.href, location.href);
        } catch {
            return false;
        }

        if (url.origin !== location.origin) return false;

        if (
            url.pathname === location.pathname &&
            url.search === location.search
        ) {
            return false;
        }

        if (
            url.pathname === "/logout" ||
            url.pathname === "/login" ||
            url.pathname.startsWith("/static/") ||
            url.pathname.startsWith("/api/")
        ) {
            return false;
        }

        return true;
    }

    async function fetchPage(url) {
        const cached = getCached(url);

        if (cached !== null) {
            return cached;
        }

        // Évite plusieurs téléchargements de la même page.
        if (pendingRequests.has(url)) {
            return pendingRequests.get(url);
        }

        const request = (async () => {
            const response = await fetch(url, {
                method: "GET",
                credentials: "same-origin",
                headers: {
                    "X-Kelyanti-Navigation": "1"
                },
                cache: "no-store"
            });

            if (!response.ok) {
                throw new Error("Page indisponible");
            }

            if (new URL(response.url).pathname === "/login") {
                throw new Error("Connexion nécessaire");
            }

            const html = await response.text();

            if (!html.includes('class="main-content"')) {
                throw new Error("Page incompatible avec la navigation rapide");
            }

            saveCache(url, html);

            return html;
        })();

        pendingRequests.set(url, request);

        try {
            return await request;
        } finally {
            pendingRequests.delete(url);
        }
    }

    function stopPageTasks() {
        if (typeof window.__kelyantiAppPageCleanup === "function") {
            window.__kelyantiAppPageCleanup();
        }

        if (typeof window.__kelyantiMinecraftCleanup === "function") {
            window.__kelyantiMinecraftCleanup();
        }
    }

    function updateTheme(parsedDocument) {
        const newBody = parsedDocument.body;

        if (!newBody) return;

        [
            "--user-accent",
            "--background",
            "--surface"
        ].forEach(name => {
            const value = newBody.style.getPropertyValue(name);

            if (value) {
                document.body.style.setProperty(name, value);
            }
        });
    }

    function updateNavigation(parsedDocument) {
        const currentSide = document.querySelector(".side-links");
        const newSide = parsedDocument.querySelector(".side-links");

        if (currentSide && newSide) {
            currentSide.innerHTML = newSide.innerHTML;
        }

        const currentMobile = document.querySelector(".mobile-navigation");
        const newMobile = parsedDocument.querySelector(".mobile-navigation");

        if (currentMobile && newMobile) {
            currentMobile.innerHTML = newMobile.innerHTML;
        }
    }

    function runPageScripts(container) {
        const scripts = Array.from(container.querySelectorAll("script"));

        scripts.forEach(oldScript => {
            const script = document.createElement("script");

            Array.from(oldScript.attributes).forEach(attribute => {
                script.setAttribute(attribute.name, attribute.value);
            });

            let code = oldScript.textContent || "";

            if (code.includes("function refreshMinecraft")) {
                if (window.__kelyantiMinecraftCleanup) {
                    window.__kelyantiMinecraftCleanup();
                }

                code = code.replace(
                    "setInterval(refreshMinecraft, 10000);",
                    "window.__kelyantiMinecraftTimer = setInterval(refreshMinecraft, 10000);"
                );

                code += `
                    window.refreshMinecraft = refreshMinecraft;
                    window.minecraftAction = minecraftAction;

                    window.__kelyantiMinecraftCleanup = function () {
                        if (window.__kelyantiMinecraftTimer) {
                            clearInterval(window.__kelyantiMinecraftTimer);
                            window.__kelyantiMinecraftTimer = null;
                        }
                    };
                `;

                script.textContent =
                    "(function () {" + code + "}).call(window);";

            } else if (!oldScript.src) {
                script.textContent = code;
            }

            oldScript.replaceWith(script);
        });
    }

    async function displayPage(url, options = {}) {
        const html = await fetchPage(url);
        const parsed = new DOMParser().parseFromString(html, "text/html");

        const newMain = parsed.querySelector(".main-content");
        const currentMain = document.querySelector(".main-content");

        if (!newMain || !currentMain) {
            location.href = url;
            return;
        }

        stopPageTasks();

        currentMain.replaceWith(newMain);

        updateNavigation(parsed);
        updateTheme(parsed);

        if (parsed.title) {
            document.title = parsed.title;
        }

        runPageScripts(newMain);

        if (!options.popstate) {
            history.pushState({ kelyanti: true }, "", url);
        }

        if (options.scroll !== false) {
            window.scrollTo({
                top: 0,
                behavior: "instant"
            });
        }

        document.dispatchEvent(
            new CustomEvent("kelyanti:page-loaded")
        );
    }

    async function navigate(url, options = {}) {
        if (navigationBusy) return;

        navigationBusy = true;

        try {
            await displayPage(url, options);
        } catch (error) {
            console.warn("Navigation rapide indisponible :", error);
            location.href = url;
        } finally {
            navigationBusy = false;
        }
    }

    // Précharge uniquement la page vers laquelle la personne
    // semble vouloir aller, au lieu de télécharger tout le menu.
    function prefetchLink(link) {
        if (!isAllowedLink(link)) return;

        const url = new URL(link.href, location.href).href;

        fetchPage(url).catch(() => {});
    }

    document.addEventListener("pointerover", event => {
        const target = event.target;

        if (!(target instanceof Element)) return;

        const link = target.closest("a[href]");

        if (link && link.closest(".app-layout")) {
            prefetchLink(link);
        }
    }, { passive: true });

    document.addEventListener("focusin", event => {
        const target = event.target;

        if (!(target instanceof Element)) return;

        const link = target.closest("a[href]");

        if (link && link.closest(".app-layout")) {
            prefetchLink(link);
        }
    });

    document.addEventListener("touchstart", event => {
        const target = event.target;

        if (!(target instanceof Element)) return;

        const link = target.closest("a[href]");

        if (link && link.closest(".app-layout")) {
            prefetchLink(link);
        }
    }, { passive: true });

    document.addEventListener("click", event => {
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) {
            return;
        }

        const target = event.target;

        if (!(target instanceof Element)) return;

        const link = target.closest("a[href]");

        if (!link || !isAllowedLink(link)) return;
        if (!link.closest(".app-layout")) return;

        event.preventDefault();

        navigate(link.href);
    });

    window.addEventListener("popstate", () => {
        navigate(location.href, {
            popstate: true
        });
    });
})();
