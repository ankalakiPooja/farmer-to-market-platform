document.addEventListener("DOMContentLoaded", function () {

    // FARMER AND BUYER REGISTRATION
    window.openLogin = function (role) {
        document.getElementById("userRole").value = role;

        document.getElementById("loginTitle").textContent =
            role + " Registration";

        document.getElementById("login").scrollIntoView({
            behavior: "smooth"
        });
    };

    // REGISTRATION FORM - MYSQL CONNECTION
    const loginForm = document.getElementById("loginForm");

    loginForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const name = document.getElementById("userName").value.trim();
        const email = document.getElementById("userEmail").value.trim();
        const mobile = document.getElementById("userPhone").value.trim();
        const role = document.getElementById("userRole").value;
        const password = document.getElementById("password").value;

        if (!name || !email || !mobile || !role || !password) {
            alert("Please fill all fields.");
            return;
        }

        try {
            const response = await fetch("/register", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    name: name,
                    email: email,
                    mobile: mobile,
                    role: role.toLowerCase(),
                    password: password
                })
            });

            const result = await response.json();

            if (response.ok) {
    window.location.href = "/registration-successful";
} else {
    alert(result.message || "Registration failed.");
}

        } catch (error) {
            alert("Server connection failed. Please try again.");
            console.error(error);
        }
    });

    // AI ASSISTANT
    const chatForm = document.getElementById("chatForm");

    if (chatForm) {
        chatForm.addEventListener("submit", function (event) {
            event.preventDefault();

            const input = document.getElementById("chatInput");
            const messages = document.getElementById("chatMessages");
            const question = input.value.trim();

            if (!question) return;

            const userMessage = document.createElement("p");
            userMessage.className = "user-message";
            userMessage.textContent = question;
            messages.appendChild(userMessage);

            const reply = document.createElement("p");
            reply.className = "bot-message";
            reply.textContent =
                "Thank you for your question! This is a demo farming assistant.";

            messages.appendChild(reply);
            input.value = "";
        });
    }

    // INTERNET CONNECTION STATUS
    function updateConnectionStatus() {
        const status = document.getElementById("connectionStatus");

        if (status) {
            status.textContent = navigator.onLine
                ? "Internet connection: Online"
                : "Internet connection: Offline";
        }
    }

    window.addEventListener("online", updateConnectionStatus);
    window.addEventListener("offline", updateConnectionStatus);

    updateConnectionStatus();

});

// PRODUCT DISPLAY FUNCTIONS
function hideAllProducts() {
    const lists = [
        "vegetable-list",
        "fruit-list",
        "grains-list",
        "farm-crops-list"
    ];

    lists.forEach(function (id) {
        const element = document.getElementById(id);
        if (element) element.style.display = "none";
    });
}

function showProduct(id) {
    hideAllProducts();

    const element = document.getElementById(id);

    if (element) {
        element.style.display = "block";
        element.scrollIntoView({
            behavior: "smooth",
            block: "nearest"
        });
    }
}

function showVegetables() {
    showProduct("vegetable-list");
}

function showFruits() {
    showProduct("fruit-list");
}

function showGrains() {
    showProduct("grains-list");
}

function showFarmcrops() {
    showProduct("farm-crops-list");
}

// ACCESSIBILITY SETTINGS
let currentFontSize = 16;

function changeFont(change) {
    currentFontSize += change * 2;

    currentFontSize = Math.max(
        12,
        Math.min(currentFontSize, 28)
    );

    document.body.style.fontSize = currentFontSize + "px";
}

function toggleContrast() {
    document.body.classList.toggle("high-contrast");
}

function resetAccessibility() {
    currentFontSize = 16;
    document.body.style.fontSize = "";
    document.body.classList.remove("high-contrast");
}