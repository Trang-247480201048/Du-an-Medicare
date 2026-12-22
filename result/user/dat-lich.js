
/*
  MediCare - Đặt lịch theo dịch vụ
  Dữ liệu: SQL Server thông qua Backend Patient
*/

const API_BASE = "/api";

const $ = id => document.getElementById(id);

const specialtySelect = $("specialty");
const serviceSelect = $("service");
const serviceHint = $("service-hint");
const doctorSelect = $("doctor");

const doctorPreview = $("doctor-preview");
const doctorAvatar = $("doctor-avatar");
const doctorName = $("doctor-name");
const doctorSpecialty = $("doctor-specialty");
const doctorStatus = $("doctor-status");

const dateInput = $("date");
const timeList = $("time-list");
const patientNameInput = $("patient-name");
const patientPhoneInput = $("patient-phone");
const reasonInput = $("reason");

const bookingButton = $("booking-btn");
const successBox = $("success-box");
const bookingCode = $("booking-code");

let doctors = [];
let services = [];
let assignments = null;
let slots = [];
let selectedTime = "";

let serviceRequest = 0;
let slotRequest = 0;
let saving = false;
let fixedDoctorId = "";

function money(amount) {
  if (amount == null) return "—";
  return Number(amount).toLocaleString("vi-VN") + " đ";
}

function todayString() {
  const d = new Date();
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0")
  ].join("-");
}
function isPastSlot(day, start) {
    const slotDate = new Date(`${day}T${start}:00`);

    return Number.isNaN(slotDate.getTime()) ||
           slotDate.getTime() <= Date.now();
}
function displayDate(value) {
  if (!value) return "—";
  const [y, m, d] = value.split("-");
  return `${d}/${m}/${y}`;
}

function selectedService() {
  return services.find(s =>
    String(s.id) === serviceSelect.value) || null;
}

function selectedDoctor() {
  return doctors.find(d =>
    String(d.id) === doctorSelect.value) || null;
}

function text(id, value) {
  const element = $(id);
  if (element) element.textContent = value;
}

function updateSummary() {
  const service = selectedService();
  const doctor = selectedDoctor();
  const specialty = specialtySelect.value || "—";

  text("summary-specialty", specialty);
  text("confirm-specialty", specialty);

  text("summary-service", service?.name || "—");
  text("confirm-service", service?.name || "—");

  text("summary-doctor", doctor?.name || "—");
  text("confirm-doctor", doctor?.name || "—");

  const day = displayDate(dateInput.value);
  text("summary-date", day);
  text("confirm-date", day);

  text("summary-time", selectedTime || "—");
  text("confirm-time", selectedTime || "—");

  text("summary-price", service ? money(service.price) : "—");
  text("confirm-price", service ? money(service.price) : "—");
}

function clearSuccess() {
  if (saving) return;
  successBox?.classList.add("hidden");
  if (bookingButton) {
    bookingButton.disabled = false;
    bookingButton.textContent = "Xác nhận đặt lịch";
  }
}

function emptyTimes(message) {
  slotRequest++;
  slots = [];
  selectedTime = "";

  timeList.replaceChildren();

  const p = document.createElement("p");
  p.className = "time-empty";
  p.textContent = message ||
    "Vui lòng chọn bác sĩ và ngày khám trước.";

  timeList.appendChild(p);
  updateSummary();
}

async function getJSON(url) {
  const response = await fetch(url, {
    credentials: "same-origin",
    cache: "no-store",
    headers: { Accept: "application/json" }
  });

  if (!response.ok) {
    throw new Error("API trả về lỗi " + response.status);
  }

  return response.json();
}

/* 1. Tải dữ liệu phân công bác sĩ - dịch vụ */

async function loadAssignments() {
  try {
    const result = await getJSON(
      `${API_BASE}/phan-cong-dich-vu`
    );

    if (result.status !== "success" ||
        !Array.isArray(result.data)) {
      throw new Error("Dữ liệu phân công không hợp lệ.");
    }

    assignments = result.data;
    return true;
  } catch (error) {
    console.error("Không tải được phân công:", error);
    assignments = null;
    if (serviceHint) {
      serviceHint.textContent =
        "Chưa kết nối được danh sách bác sĩ phụ trách dịch vụ.";
    }
    return false;
  }
}

/* 2. Tải bác sĩ */

async function loadDoctors() {
  doctorSelect.disabled = true;
  doctorSelect.replaceChildren(
    new Option("Đang tải bác sĩ...", "")
  );

  try {
    const result = await getJSON(`${API_BASE}/bac-si`);

    if (result.status !== "success" ||
        !Array.isArray(result.data)) {
      throw new Error("Danh sách bác sĩ không hợp lệ.");
    }

    doctors = result.data;
    updateDoctors();
  } catch (error) {
    console.error(error);
    doctorSelect.replaceChildren(
      new Option("Không tải được bác sĩ", "")
    );
    doctorSelect.disabled = true;
  }
}

/* 3. Chỉ hiện bác sĩ được phân công dịch vụ */
function updateDoctors(preferredId = "") {
  const service = selectedService();
  const previous = preferredId || doctorSelect.value;

  doctorSelect.replaceChildren(
    new Option("-- Chọn bác sĩ --", "")
  );

  doctorSelect.disabled = true;
  doctorPreview?.classList.add("hidden");

  emptyTimes();

  // Đặt lịch trực tiếp từ trang bác sĩ
  if (fixedDoctorId) {
    const doctor = doctors.find(d =>
      String(d.id) === String(fixedDoctorId) &&
      d.specialty === specialtySelect.value &&
      d.active !== false
    );

    if (!doctor) {
      doctorSelect.options[0].text =
        "Bác sĩ không còn khả dụng";
      return;
    }

    if (service && !assignments?.some(a =>
      String(a.id) === String(service.id) &&
      String(a.doctor_id) === String(doctor.id)
    )) {
      doctorSelect.options[0].text =
        "Bác sĩ không phụ trách dịch vụ này";
      return;
    }

    doctorSelect.replaceChildren(
      new Option(
        doctor.room
          ? `${doctor.name} - ${doctor.room}`
          : doctor.name,
        String(doctor.id)
      )
    );

    doctorSelect.value = String(doctor.id);
    doctorSelect.disabled = true;

    updateDoctorPreview();
    updateSummary();
    return;
  }

  // Đặt lịch thông thường
  if (!service) {
    doctorSelect.options[0].text =
      "-- Chọn dịch vụ trước --";
    return;
  }

  if (!assignments) {
    doctorSelect.options[0].text =
      "Chưa có dữ liệu phân công";
    return;
  }

  const permitted = new Set(
    assignments.filter(a =>
      String(a.id) === String(service.id)
    ).map(a => String(a.doctor_id))
  );

  const matching = doctors.filter(d =>
    d.specialty === specialtySelect.value &&
    permitted.has(String(d.id)) &&
    d.active !== false
  );

  if (!matching.length) {
    doctorSelect.options[0].text =
      "Dịch vụ chưa có bác sĩ phù hợp";
    return;
  }

  for (const doctor of matching) {
    doctorSelect.add(new Option(
      doctor.room
        ? `${doctor.name} - ${doctor.room}`
        : doctor.name,
      String(doctor.id)
    ));
  }

  doctorSelect.disabled = false;

  if (matching.some(d =>
    String(d.id) === String(previous)
  )) {
    doctorSelect.value = String(previous);
    updateDoctorPreview();
  }

  updateSummary();
}

/* 4. Tải dịch vụ theo chuyên khoa */

async function loadServices() {
  const specialty = specialtySelect.value;
  const currentRequest = ++serviceRequest;

  services = [];
  serviceSelect.disabled = true;
  serviceSelect.replaceChildren(
    new Option(
      specialty
        ? "Đang tải dịch vụ..."
        : "Chọn chuyên khoa trước",
      ""
    )
  );

  updateDoctors();

  if (!specialty) {
    updateSummary();
    return;
  }

  try {
    const result = await getJSON(
      `${API_BASE}/dich-vu-kham?` +
      `chuyen_khoa=${encodeURIComponent(specialty)}`
    );

    if (currentRequest !== serviceRequest ||
        specialty !== specialtySelect.value) return;

    if (result.status !== "success" ||
        !Array.isArray(result.data)) {
      throw new Error("Dữ liệu dịch vụ không hợp lệ.");
    }

    // MediCare đang đặt mỗi lượt khám 30 phút.
    services = result.data.filter(s =>
  Number(s.duration_minutes) === 30 &&
  s.active !== false &&
  (
    !fixedDoctorId ||
    assignments?.some(a =>
      String(a.id) === String(s.id) &&
      String(a.doctor_id) === String(fixedDoctorId)
    )
  )
);

    serviceSelect.replaceChildren(
      new Option("-- Chọn dịch vụ khám --", "")
    );

    for (const service of services) {
      serviceSelect.add(new Option(
        `${service.name} - ${money(service.price)}`,
        String(service.id)
      ));
    }

    serviceSelect.disabled = services.length === 0;

    if (serviceHint) {
  if (fixedDoctorId) {
    serviceHint.textContent = services.length
      ? `Có ${services.length} dịch vụ do bác sĩ này phụ trách.`
      : "Bác sĩ chưa có dịch vụ đặt trực tuyến.";
  } else {
    serviceHint.textContent = services.length
      ? `Có ${services.length} dịch vụ để đặt lịch.`
      : "Chuyên khoa chưa có dịch vụ đặt trực tuyến.";
  }
}
  } catch (error) {
    if (currentRequest !== serviceRequest) return;

    console.error(error);
    serviceSelect.replaceChildren(
      new Option("Không tải được dịch vụ", "")
    );
    serviceSelect.disabled = true;

    if (serviceHint) {
      serviceHint.textContent = error.message;
    }
  }

  updateDoctors();
  updateSummary();
}

/* 5. Hiển thị thông tin bác sĩ được chọn */

function updateDoctorPreview() {
  clearSuccess();

  const doctor = selectedDoctor();

  if (!doctor) {
    doctorPreview?.classList.add("hidden");
    emptyTimes();
    return;
  }

  doctorPreview?.classList.remove("hidden");

  text("doctor-name", doctor.name);
  text("doctor-specialty",
    `${doctor.specialty} • ` +
    (doctor.room || "Chưa cập nhật phòng")
  );
  text("doctor-status", "Đang hoạt động");

  if (doctorAvatar) {
    const words = doctor.name
      .replace(/^BS\.?\s*/i, "")
      .split(/\s+/).filter(Boolean);

    doctorAvatar.textContent = words
      .slice(-2).map(w => w[0]).join("").toUpperCase();
  }

  emptyTimes();

  if (dateInput.value) {
    loadAvailableTimes();
  }

  updateSummary();
}

/* 6. Lấy lịch làm việc của bác sĩ */

async function loadAvailableTimes() {
  const doctor = selectedDoctor();
  const service = selectedService();
  const day = dateInput.value;

  if (!service) {
    emptyTimes("Vui lòng chọn dịch vụ khám trước.");
    return;
  }

  if (!doctor || !day) {
    emptyTimes();
    return;
  }

  const requestId = ++slotRequest;
  slots = [];
  selectedTime = "";

  timeList.replaceChildren();
  const loading = document.createElement("p");
  loading.className = "time-empty";
  loading.textContent = "Đang kiểm tra giờ khám...";
  timeList.appendChild(loading);

  updateSummary();

  try {
    const query = new URLSearchParams({
      bac_si_id: doctor.id,
      ngay_kham: day
    });

    const result = await getJSON(
      `${API_BASE}/lich-lam-viec?${query}`
    );

    if (requestId !== slotRequest ||
        doctorSelect.value !== String(doctor.id) ||
        dateInput.value !== day) return;

    if (result.status !== "success" ||
        !Array.isArray(result.data)) {
      throw new Error("Không đọc được lịch làm việc.");
    }

    slots = result.data;
    renderTimes();
  } catch (error) {
    if (requestId !== slotRequest) return;
    console.error(error);
    emptyTimes("Không tải được giờ khám. Vui lòng thử lại.");
  }
}

/* 7. Hiển thị các khung giờ */

function renderTimes() {
  timeList.replaceChildren();
  selectedTime = "";

  if (!slots.length) {
    emptyTimes("Bác sĩ chưa có ca làm việc trong ngày này.");
    return;
  }

  for (const slot of slots) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "time-btn";
    button.textContent = slot.time;

        const expired = slot.expired === true ||
        isPastSlot(dateInput.value, slot.start);

    if (!slot.available || expired) {
      button.disabled = true;
      button.classList.add("unavailable");

      button.title = expired
        ? "Khung giờ đã qua."
        : "Khung giờ đã đặt hoặc không khả dụng.";
    } else {
      button.classList.add("available");

      button.addEventListener("click", () => {
        if (isPastSlot(dateInput.value, slot.start)) {
          alert("Khung giờ đã qua. Vui lòng chọn giờ khác.");
          loadAvailableTimes();
          return;
        }
        timeList.querySelectorAll(".time-btn").forEach(b =>
          b.classList.remove("selected")
        );

        button.classList.add("selected");
        selectedTime = slot.time;

        clearSuccess();
        updateSummary();
      });
    }

    timeList.appendChild(button);
  }

  updateSummary();
}

/* 8. Xác nhận đặt lịch */

async function handleBooking() {
  if (saving) return;

  const specialty = specialtySelect.value;
  const service = selectedService();
  const doctor = selectedDoctor();

  const date = dateInput.value;
  const patientName = patientNameInput.value.trim();
  const phone = patientPhoneInput.value
    .trim().replace(/\s/g, "");
  const reason = reasonInput.value.trim();

  if (!specialty || !service || !doctor) {
    alert("Vui lòng chọn chuyên khoa, dịch vụ và bác sĩ.");
    return;
  }

  if (!assignments?.some(a =>
    String(a.id) === String(service.id) &&
    String(a.doctor_id) === String(doctor.id)
  )) {
    alert("Bác sĩ không được phân công dịch vụ này.");
    return;
  }

  if (!date || date < todayString()) {
    alert("Vui lòng chọn ngày khám hợp lệ.");
    return;
  }

  if (!selectedTime) {
    alert("Vui lòng chọn khung giờ khám.");
    return;
  }

  if (!patientName) {
    alert("Vui lòng nhập tên bệnh nhân.");
    return;
  }

  if (!/^(0\d{9}|\+84\d{9})$/.test(phone)) {
    alert("Số điện thoại không hợp lệ.");
    return;
  }

  const slot = slots.find(s =>
    s.time === selectedTime && s.available
  );

  if (!slot || isPastSlot(date, slot.start)) {
    alert("Khung giờ không còn khả dụng.");
    await loadAvailableTimes();
    return;
  }

  saving = true;
  bookingButton.disabled = true;
  bookingButton.textContent = "Đang lưu lịch khám...";

  try {
    const response = await fetch(`${API_BASE}/lich-hen`, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json"
      },
      body: JSON.stringify({
        ho_ten: patientName,
        so_dien_thoai: phone,
        bac_si: doctor.name,
        bac_si_id: doctor.id,
        dich_vu_id: service.id,
        ngay_kham: date,
        gio_kham: slot.start,
        ly_do: reason
      })
    });

    const result = await response.json();

    if (!response.ok || result.status !== "success") {
      throw new Error(
        result.message || "Không lưu được lịch hẹn."
      );
    }

    const code = result.code ||
      `LH-${String(result.id).padStart(6, "0")}`;

    const latest = {
      id: result.id,
      code,
      specialty,
      serviceId: service.id,
      serviceName: result.ten_dich_vu || service.name,
      doctor: doctor.name,
      doctorId: doctor.id,
      date,
      time: selectedTime,
      patientName,
      patientPhone: phone,
      reason,
      consultationFee:
        result.gia_tai_thoi_diem_dat ?? service.price,
      createdAt: new Date().toISOString()
    };

    localStorage.setItem(
      "medicareLatestBooking",
      JSON.stringify(latest)
    );

    text("booking-code", code);
    successBox?.classList.remove("hidden");

    alert("Đặt lịch thành công!\nMã lịch hẹn: " + code);

    // Tải lại giờ để không đặt trùng.
    await loadAvailableTimes();

    successBox?.classList.remove("hidden");
    bookingButton.textContent = "Đã đặt lịch";
  } catch (error) {
    console.error(error);
    alert("Không thể đặt lịch: " + error.message);
    bookingButton.disabled = false;
    bookingButton.textContent = "Xác nhận đặt lịch";
  } finally {
    saving = false;
  }
}

/* 9. Nhận bác sĩ và dịch vụ từ trang bac-si.html */

async function restoreSelection() {
  const specialty = localStorage.getItem("selectedSpecialty");
  const serviceId = localStorage.getItem("selectedServiceId");
  const doctorId = localStorage.getItem("selectedDoctorId");
  const doctorName = localStorage.getItem("selectedDoctor");

  try {
    if (!specialty) return;

    const exists = Array.from(specialtySelect.options)
      .some(o => o.value === specialty);

    if (!exists) return;

    const doctor = doctors.find(d =>
      d.specialty === specialty &&
      d.active !== false &&
      (doctorId
        ? String(d.id) === String(doctorId)
        : d.name === doctorName)
    );

    specialtySelect.value = specialty;

    // Ghi nhớ và cố định bác sĩ được chọn
    if (doctor) {
      fixedDoctorId = String(doctor.id);
      specialtySelect.disabled = true;
    }

    // Tải dịch vụ phù hợp với bác sĩ
    await loadServices();

    // Nếu đã chọn dịch vụ từ trang bác sĩ
    if (serviceId && services.some(s =>
      String(s.id) === String(serviceId)
    )) {
      serviceSelect.value = String(serviceId);
    }

    // Hiển thị bác sĩ ngay lập tức
    updateDoctors(fixedDoctorId);
    updateSummary();

  } finally {
    [
      "selectedSpecialty",
      "selectedServiceId",
      "selectedDoctorId",
      "selectedDoctor",
      "selectedRoom"
    ].forEach(key => localStorage.removeItem(key));
  }
}
/* 10. Sự kiện */

specialtySelect?.addEventListener("change", async () => {
  clearSuccess();
  await loadServices();
});

serviceSelect?.addEventListener("change", () => {
  clearSuccess();
  updateDoctors();
});

doctorSelect?.addEventListener("change", updateDoctorPreview);

dateInput?.addEventListener("change", () => {
  clearSuccess();

  if (dateInput.value < todayString()) {
    alert("Không thể đặt lịch trong quá khứ.");
    dateInput.value = "";
  }

  loadAvailableTimes();
});

bookingButton?.addEventListener("click", handleBooking);

/* 11. Khởi tạo */

async function initialize() {
  if (!specialtySelect || !serviceSelect ||
      !doctorSelect || !dateInput || !timeList) {
    console.error("HTML đặt lịch đang thiếu phần tử cần thiết.");
    return;
  }

  dateInput.min = todayString();

  emptyTimes();
  updateSummary();

  await loadAssignments();
  await loadDoctors();

  if (specialtySelect.value) {
    await loadServices();
  }

  await restoreSelection();
}

initialize();
