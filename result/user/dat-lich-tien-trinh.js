
document.addEventListener("DOMContentLoaded", function () {
    const steps = document.querySelectorAll(".progress-step");

    // Tìm các trường nhập liệu trên trang đặt lịch
    const specialty = document.querySelector(
        '#specialty, #specialty-select, select[name="specialty"]'
    );

    const doctor = document.querySelector(
        '#doctor, #doctor-select, select[name="doctor"]'
    );

    const date = document.querySelector(
        '#appointment-date, #booking-date, #date, input[type="date"]'
    );

    const timeList = document.querySelector(".time-list");

    const fullName = document.querySelector(
        '#fullname, #full-name, #patient-name, input[name="fullname"]'
    );

    const phone = document.querySelector(
        '#phone, #patient-phone, input[name="phone"]'
    );

    function hasValue(element) {
        return Boolean(
            element &&
            element.value &&
            element.value.trim() !== ""
        );
    }

    function hasSelectedTime() {
        return Boolean(
            document.querySelector(
                ".time-btn.selected, .time-btn.active, " +
                'input[name="time"]:checked'
            )
        );
    }

    function updateProgress() {
        if (!steps.length) return;

        let currentStep = 1;

        if (hasValue(specialty)) {
            currentStep = 2;
        }

        if (hasValue(specialty) && hasValue(doctor)) {
            currentStep = 3;
        }

        if (
            hasValue(specialty) &&
            hasValue(doctor) &&
            hasValue(date) &&
            hasSelectedTime()
        ) {
            currentStep = 4;
        }

        if (
            currentStep === 4 &&
            hasValue(fullName) &&
            hasValue(phone)
        ) {
            currentStep = 5;
        }

        steps.forEach((step, index) => {
            const stepNumber = index + 1;

            step.classList.toggle(
                "active",
                stepNumber === currentStep
            );

            step.classList.toggle(
                "completed",
                stepNumber < currentStep
            );

            if (stepNumber === currentStep) {
                step.setAttribute("aria-current", "step");
            } else {
                step.removeAttribute("aria-current");
            }
        });
    }

    // Theo dõi khi người dùng thay đổi form
    document.addEventListener("change", updateProgress);
    document.addEventListener("input", updateProgress);

    // Theo dõi khi chọn khung giờ
    if (timeList) {
        timeList.addEventListener("click", function () {
            // Đợi JS đặt lịch cập nhật trạng thái selected
            setTimeout(updateProgress, 0);
        });
    }

    // Theo dõi khi danh sách giờ được tạo lại từ API
    if (timeList) {
        const observer = new MutationObserver(updateProgress);

        observer.observe(timeList, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["class", "disabled"]
        });
    }

    updateProgress();
});
