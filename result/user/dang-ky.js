
document.addEventListener("DOMContentLoaded", function () {
    const API_BASE = "/api";

    const form = document.getElementById("registerForm");
    const fullname = document.getElementById("fullname");
    const birthday = document.getElementById("birthday");
    const phone = document.getElementById("phone");
    const email = document.getElementById("email");
    const password = document.getElementById("password");
    const confirmPassword = document.getElementById("confirmPassword");
    const terms = document.getElementById("terms");
    const message = document.getElementById("registerMessage");

    // =======================================
    // 1. LỊCH CHỌN NGÀY SINH
    // =======================================

    const pickerWrap = document.getElementById("birthPickerWrap");
    const picker = document.getElementById("birthCalendar");
    const trigger = document.getElementById("birthTrigger");
    const display = document.getElementById("birthDisplay");
    const yearSelect = document.getElementById("birthYear");
    const monthSelect = document.getElementById("birthMonth");
    const daysGrid = document.getElementById("birthDays");

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    let shownYear = today.getFullYear() - 20;
    let shownMonth = today.getMonth();

    const pad = value => String(value).padStart(2, "0");

    const isoLocal = date =>
        `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

    // Danh sách năm sinh
    for (let year = today.getFullYear(); year >= 1900; year--) {
        yearSelect.add(
            new Option(String(year), String(year))
        );
    }

    // Danh sách tháng
    for (let month = 0; month < 12; month++) {
        monthSelect.add(
            new Option(`Tháng ${month + 1}`, String(month))
        );
    }

    // =======================================
    // 2. HIỂN THỊ LỊCH
    // =======================================

    function renderBirthCalendar() {
        yearSelect.value = String(shownYear);
        monthSelect.value = String(shownMonth);

        daysGrid.replaceChildren();

        const start = new Date(
            shownYear,
            shownMonth,
            1
        ).getDay();

        const total = new Date(
            shownYear,
            shownMonth + 1,
            0
        ).getDate();

        // Ô trống đầu tháng
        for (let i = 0; i < start; i++) {
            const empty = document.createElement("span");
            empty.className = "mc-birth-empty";
            daysGrid.appendChild(empty);
        }

        // Các ngày trong tháng
        for (let day = 1; day <= total; day++) {
            const current = new Date(
                shownYear,
                shownMonth,
                day
            );

            const button = document.createElement("button");
            button.type = "button";
            button.textContent = String(day);

            // Không cho chọn ngày tương lai
            button.disabled = current > today;

            button.setAttribute(
                "aria-label",
                `${pad(day)}/${pad(shownMonth + 1)}/${shownYear}`
            );

            button.setAttribute(
                "aria-pressed",
                String(birthday.value === isoLocal(current))
            );

            button.addEventListener("click", function () {
                // Giá trị dành cho Backend SQL
                birthday.value = isoLocal(current);

                // Giá trị hiển thị ngoài giao diện
                display.textContent =
                    `${pad(day)}/${pad(shownMonth + 1)}/${shownYear}`;

                const error = document.getElementById(
                    "birthdayError"
                );

                if (error) error.textContent = "";

                closeBirthCalendar();
            });

            daysGrid.appendChild(button);
        }

        document.getElementById("birthNext").disabled =
            shownYear === today.getFullYear() &&
            shownMonth === today.getMonth();
    }

    // =======================================
    // 3. MỞ / ĐÓNG LỊCH
    // =======================================

    function openBirthCalendar() {
        if (birthday.value) {
            const [year, month] = birthday.value
                .split("-")
                .map(Number);

            shownYear = year;
            shownMonth = month - 1;
        }

        renderBirthCalendar();

        picker.hidden = false;
        trigger.setAttribute("aria-expanded", "true");
    }

    function closeBirthCalendar() {
        picker.hidden = true;
        trigger.setAttribute("aria-expanded", "false");
    }

    trigger.addEventListener("click", function () {
        if (picker.hidden) {
            openBirthCalendar();
        } else {
            closeBirthCalendar();
        }
    });

    // =======================================
    // 4. CHUYỂN THÁNG
    // =======================================

    document.getElementById("birthPrev")
        .addEventListener("click", function () {
            shownMonth--;

            if (shownMonth < 0) {
                shownMonth = 11;
                shownYear--;
            }

            if (shownYear < 1900) {
                shownYear = 1900;
                shownMonth = 0;
            }

            renderBirthCalendar();
        });

    document.getElementById("birthNext")
        .addEventListener("click", function () {
            shownMonth++;

            if (shownMonth > 11) {
                shownMonth = 0;
                shownYear++;
            }

            if (
                shownYear > today.getFullYear() ||
                (
                    shownYear === today.getFullYear() &&
                    shownMonth > today.getMonth()
                )
            ) {
                shownYear = today.getFullYear();
                shownMonth = today.getMonth();
            }

            renderBirthCalendar();
        });

    // =======================================
    // 5. CHỌN NĂM VÀ THÁNG
    // =======================================

    yearSelect.addEventListener("change", function () {
        shownYear = Number(yearSelect.value);

        if (
            shownYear === today.getFullYear() &&
            shownMonth > today.getMonth()
        ) {
            shownMonth = today.getMonth();
        }

        renderBirthCalendar();
    });

    monthSelect.addEventListener("change", function () {
        shownMonth = Number(monthSelect.value);

        if (
            shownYear === today.getFullYear() &&
            shownMonth > today.getMonth()
        ) {
            shownMonth = today.getMonth();
        }

        renderBirthCalendar();
    });

    // =======================================
    // 6. NÚT HÔM NAY / XÓA NGÀY
    // =======================================

    document.getElementById("birthToday")
        .addEventListener("click", function () {
            birthday.value = isoLocal(today);

            display.textContent =
                `${pad(today.getDate())}/${pad(today.getMonth() + 1)}/${today.getFullYear()}`;

            closeBirthCalendar();
        });

    document.getElementById("birthClear")
        .addEventListener("click", function () {
            birthday.value = "";
            display.textContent = "dd/mm/yyyy";

            closeBirthCalendar();
        });

    // Nhấn ra ngoài để đóng lịch
    document.addEventListener("pointerdown", function (event) {
        if (!pickerWrap.contains(event.target)) {
            closeBirthCalendar();
        }
    });

    // ESC để đóng lịch
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && !picker.hidden) {
            closeBirthCalendar();
            trigger.focus();
        }
    });

    // Reset form
    form.addEventListener("reset", function () {
        display.textContent = "dd/mm/yyyy";
        closeBirthCalendar();
    });

    // =======================================
    // 7. XỬ LÝ LỖI FORM ĐĂNG KÝ
    // =======================================

    function clearErrors() {
        [
            "fullnameError",
            "birthdayError",
            "phoneError",
            "emailError",
            "passwordError",
            "confirmPasswordError",
            "termsError"
        ].forEach(function (id) {
            const element = document.getElementById(id);

            if (element) {
                element.textContent = "";
            }
        });

        message.className = "register-message";
        message.textContent = "";
    }

    function showMessage(text, type) {
        message.className = "register-message " + type;
        message.textContent = text;
    }

    function showError(id, text) {
        const element = document.getElementById(id);

        if (element) {
            element.textContent = text;
        }
    }

    function isValidEmail(value) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
    }

    function isValidPhone(value) {
        return /^(0[0-9]{9,10}|\+84[0-9]{9,10})$/.test(
            value.replace(/\s/g, "")
        );
    }

    // =======================================
    // 8. GỬI ĐĂNG KÝ ĐẾN FLASK
    // =======================================

    form.addEventListener("submit", async function (event) {
        event.preventDefault();
        clearErrors();

        let valid = true;

        const fullNameValue = fullname.value.trim();
        const birthdayValue = birthday.value;
        const phoneValue = phone.value.replace(/\s/g, "");
        const emailValue = email.value.trim().toLowerCase();
        const passwordValue = password.value;

        if (!fullNameValue) {
            showError(
                "fullnameError",
                "Vui lòng nhập họ và tên."
            );
            valid = false;
        }

        if (!birthdayValue) {
            showError(
                "birthdayError",
                "Vui lòng chọn ngày sinh."
            );
            valid = false;
        } else if (birthdayValue > isoLocal(today)) {
            showError(
                "birthdayError",
                "Ngày sinh không được ở tương lai."
            );
            valid = false;
        }

        if (!phoneValue) {
            showError(
                "phoneError",
                "Vui lòng nhập số điện thoại."
            );
            valid = false;
        } else if (!isValidPhone(phoneValue)) {
            showError(
                "phoneError",
                "Số điện thoại không hợp lệ."
            );
            valid = false;
        }

        if (!emailValue) {
            showError(
                "emailError",
                "Vui lòng nhập email."
            );
            valid = false;
        } else if (!isValidEmail(emailValue)) {
            showError(
                "emailError",
                "Email không hợp lệ."
            );
            valid = false;
        }

        if (passwordValue.length < 8) {
            showError(
                "passwordError",
                "Mật khẩu phải có ít nhất 8 ký tự."
            );
            valid = false;
        }

        if (confirmPassword.value !== passwordValue) {
            showError(
                "confirmPasswordError",
                "Mật khẩu nhập lại không khớp."
            );
            valid = false;
        }

        if (!terms.checked) {
            showError(
                "termsError",
                "Vui lòng đồng ý với điều khoản sử dụng."
            );
            valid = false;
        }

        if (!valid) return;

        const submitButton = form.querySelector(
            '[type="submit"]'
        );

        if (submitButton) {
            submitButton.disabled = true;
        }

        try {
            const response = await fetch(
                `${API_BASE}/auth/register`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    credentials: "include",
                    body: JSON.stringify({
                        fullname: fullNameValue,
                        birthday: birthdayValue,
                        phone: phoneValue,
                        email: emailValue,
                        password: passwordValue
                    })
                }
            );

            const result = await response.json();

            if (!response.ok || !result.success) {
                showMessage(
                    result.message ||
                    "Đăng ký không thành công.",
                    "error"
                );
                return;
            }

            showMessage(
                "Đăng ký tài khoản thành công! Đang chuyển đến trang đăng nhập...",
                "success"
            );

            form.reset();

            setTimeout(function () {
                window.location.href = "dang-nhap.html";
            }, 1200);

        } catch (error) {
            console.error("Lỗi đăng ký:", error);

            showMessage(
                "Không thể kết nối backend. Hãy kiểm tra Flask và kết nối mạng.",
                "error"
            );
        } finally {
            if (submitButton) {
                submitButton.disabled = false;
            }
        }
    });

    // =======================================
    // 9. ĐIỀU KHOẢN SỬ DỤNG
    // =======================================

    const termsLink = document.getElementById("termsLink");

    if (termsLink) {
        termsLink.addEventListener("click", function (event) {
            event.preventDefault();

            alert(
                "Điều khoản sử dụng MediCare sẽ được hoàn thiện trong phiên bản chính thức."
            );
        });
    }
});
