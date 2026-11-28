
document.addEventListener("DOMContentLoaded", () => {
    const nav = document.querySelector(".mobile-navigation");
    if (!nav) return;

    const links = nav.querySelectorAll("a");
    const prefetched = new Set();

    function prepare(link) {
        if (!link || prefetched.has(link.href)) return;

        const url = new URL(link.href, location.href);

        if (url.origin !== location.origin) return;
        if (navigator.connection?.saveData) return;

        prefetched.add(link.href);

        const hint = document.createElement("link");
        hint.rel = "prefetch";
        hint.href = link.href;
        document.head.appendChild(hint);
    }

    links.forEach(link => {
        link.addEventListener("pointerenter", () => prepare(link));
        link.addEventListener("touchstart", () => prepare(link), {
            passive: true,
            once: true
        });

        link.addEventListener("pointerdown", () => {
            links.forEach(item => item.classList.remove("tap-active"));
            link.classList.add("tap-active");
        });
    });
});
