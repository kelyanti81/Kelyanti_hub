
(() => {
    "use strict";

    const navigation = document.querySelector(".mobile-navigation");

    if (!navigation) return;

    const prefetched = new Set();
    const MAX_PREFETCH = 6;

    const connection = navigator.connection ||
        navigator.mozConnection ||
        navigator.webkitConnection;

    function canPrefetch() {
        if (location.protocol !== "https:") return false;
        if (connection?.saveData) return false;

        const effectiveType = connection?.effectiveType;

        if (effectiveType === "slow-2g" || effectiveType === "2g") {
            return false;
        }

        return true;
    }

    function prefetchLink(link) {
        if (!link || !canPrefetch()) return;

        const href = link.href;

        if (!href || prefetched.has(href)) return;
        if (prefetched.size >= MAX_PREFETCH) return;

        let url;

        try {
            url = new URL(href, location.href);
        } catch {
            return;
        }

        if (url.origin !== location.origin) return;
        if (url.pathname === location.pathname) return;
        if (url.pathname === "/logout") return;

        prefetched.add(href);

        const hint = document.createElement("link");
        hint.rel = "prefetch";
        hint.as = "document";
        hint.href = url.href;

        document.head.appendChild(hint);
    }

    function findLink(event) {
        const target = event.target;

        if (!(target instanceof Element)) return null;

        return target.closest("a[href]");
    }

    navigation.addEventListener("pointerover", event => {
        const link = findLink(event);

        if (link) {
            prefetchLink(link);
        }
    }, { passive: true });

    navigation.addEventListener("focusin", event => {
        const link = findLink(event);

        if (link) {
            prefetchLink(link);
        }
    });

    navigation.addEventListener("pointerdown", event => {
        const link = findLink(event);

        if (!link) return;

        navigation.querySelectorAll("a.tap-active").forEach(item => {
            item.classList.remove("tap-active");
        });

        link.classList.add("tap-active");
    }, { passive: true });

    function removeTapEffect() {
        navigation.querySelectorAll("a.tap-active").forEach(link => {
            link.classList.remove("tap-active");
        });
    }

    navigation.addEventListener("pointerup", removeTapEffect, { passive: true });
    navigation.addEventListener("pointercancel", removeTapEffect, { passive: true });
    window.addEventListener("pagehide", removeTapEffect);
})();
