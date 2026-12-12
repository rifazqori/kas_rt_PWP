// Kas RT Digital - Dashboard Interactions

document.addEventListener("DOMContentLoaded", function () {
    // 1. Mobile sidebar toggle
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebarOverlay");
    const toggleBtn = document.getElementById("menuToggle");

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove("open");
        if (overlay) overlay.classList.remove("show");
    }

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", function () {
            sidebar.classList.toggle("open");
            if (overlay) overlay.classList.toggle("show");
        });
    }

    if (overlay) {
        overlay.addEventListener("click", closeSidebar);
    }

    // 2. Table row filter (untuk filter transaksi publik: Semua / Pemasukan / Pengeluaran)
    const filterButtons = document.querySelectorAll("[data-filter]");
    const filterRows = document.querySelectorAll("[data-category]");

    filterButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
            const target = btn.getAttribute("data-filter");

            filterButtons.forEach(function (b) {
                b.classList.remove("active");
            });
            btn.classList.add("active");

            filterRows.forEach(function (row) {
                const cat = row.getAttribute("data-category");
                if (target === "all" || cat === target) {
                    row.style.display = "";
                } else {
                    row.style.display = "none";
                }
            });
        });
    });

    // 3. Copy nomor rekening bendahara (Dashboard Warga)
    const copyBtn = document.getElementById("copyRekeningBtn");
    if (copyBtn) {
        copyBtn.addEventListener("click", function () {
            const rek = copyBtn.getAttribute("data-rekening") || "";
            if (navigator.clipboard && rek) {
                navigator.clipboard.writeText(rek).then(function () {
                    const original = copyBtn.textContent;
                    copyBtn.textContent = "Tersalin!";
                    setTimeout(function () {
                        copyBtn.textContent = original;
                    }, 1800);
                });
            }
        });
    }
});
