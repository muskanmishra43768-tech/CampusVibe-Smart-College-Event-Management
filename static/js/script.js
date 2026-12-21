document.addEventListener("DOMContentLoaded", function () {

    // Mobile Sidebar Toggle
    const menuButtons = document.querySelectorAll(
        ".admin-menu-toggle, .menu-toggle"
    );

    menuButtons.forEach(button => {
        button.addEventListener("click", function () {
            const sidebar = document.querySelector(
                ".admin-sidebar, .sidebar"
            );

            if (sidebar) {
                sidebar.classList.toggle("open");
            }
        });
    });

    // Student Sidebar Toggle
    const studentMenu = document.querySelector(".student-menu-toggle");

    if (studentMenu) {
        studentMenu.addEventListener("click", function () {
            document.querySelector(".student-sidebar")?.classList.toggle("open");
        });
    }

    // Flash Message Auto Hide
    const alerts = document.querySelectorAll(
        ".alert, .admin-alert, .flash-message"
    );

    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.transition = "opacity 0.5s";
            alert.style.opacity = "0";

            setTimeout(() => alert.remove(), 500);
        }, 4500);
    });

    // Confirm Delete
    document.querySelectorAll(".delete-confirm").forEach(button => {
        button.addEventListener("click", function (event) {
            if (!confirm("Are you sure you want to delete this item?")) {
                event.preventDefault();
            }
        });
    });

    // Current Year
    document.querySelectorAll(".current-year").forEach(element => {
        element.textContent = new Date().getFullYear();
    });

});