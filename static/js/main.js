// main.js — students will add JavaScript here as features are built

document.querySelectorAll(".alert-close").forEach((button) => {
    button.addEventListener("click", () => {
        button.closest(".alert").remove();
    });
});
