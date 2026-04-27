document.addEventListener("DOMContentLoaded", () => {
    const alerts = document.querySelectorAll(".metro-alert");
    alerts.forEach((alert) => {
        window.setTimeout(() => {
            alert.classList.add("fade");
            window.setTimeout(() => alert.remove(), 300);
        }, 3200);
    });
});
