
document.addEventListener("DOMContentLoaded", () => {
  const $ = id => document.getElementById(id);
  const API = "/api";

  const grid = $("doctorGrid");
  const search = $("doctorSearch");
  const filter = $("specialtyFilter");
  const searchBtn = $("searchDoctorBtn");
  const count = $("doctorCount");
  const empty = $("noDoctor");

  const modal = $("doctorModal");
  const closeBtn = $("closeModal");
  const bookBtn = $("modalBookBtn");
  const servicesBox = $("modalServices");

  let doctors = [];
  let selectedDoctor = null;
  let doctorServices = [];
  let assignments = null;
  let requestCounter = 0;

  function value(obj, fields, fallback = "") {
    for (const field of fields) {
      const v = obj?.[field];
      if (v !== undefined && v !== null &&
          String(v).trim() !== "") {
        return String(v).trim();
      }
    }
    return fallback;
  }

  function normalizeDoctor(raw) {
    const skills = value(raw,
      ["skills", "chuyen_mon", "chuyenMon", "ChuyenMon"],
      "Chưa cập nhật"
    );

    const workplace = value(raw,
      ["workplace", "noi_cong_tac", "NoiCongTac"]
    );

    return {
      id: value(raw, ["id", "Id", "IdBacSi", "MaBacSi"]),
      name: value(raw,
        ["name", "fullname", "full_name", "ho_ten", "HoTen"],
        "Chưa cập nhật"
      ),
      specialty: value(raw,
        ["specialty", "specialtyName", "chuyen_khoa",
         "ten_chuyen_khoa", "TenChuyenKhoa"],
        "Chưa phân loại"
      ),
      room: value(raw,
        ["room", "phong_kham", "PhongKham"],
        "Chưa cập nhật phòng khám"
      ),
      degree: value(raw,
        ["degree", "hoc_vi", "hocVi", "HocVi"],
        "Chưa cập nhật"
      ),
      experience: value(raw,
        ["experience", "kinh_nghiem", "KinhNghiem"],
        "Chưa cập nhật"
      ),
      skills,
      workplace,
      phone: value(raw, ["phone", "so_dien_thoai", "SoDienThoai"]),
      email: value(raw, ["email", "Email"]),
      description: value(raw,
        ["description", "gioi_thieu", "GioiThieu"],
        skills + (workplace ? "\nNơi công tác: " + workplace : "")
      )
    };
  }

  function avatar(name) {
    const words = String(name || "")
      .replace(/^BS\.?\s*/i, "")
      .trim().split(/\s+/).filter(Boolean);

    return words.length > 1
      ? (words[0][0] + words[words.length - 1][0]).toUpperCase()
      : (words[0] || "BS").slice(0, 2).toUpperCase();
  }

  function money(amount) {
    return Number(amount).toLocaleString("vi-VN") + " đ";
  }

  async function getJSON(url) {
    const response = await fetch(url, {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" }
    });

    if (!response.ok) {
      throw new Error("API lỗi " + response.status);
    }

    return response.json();
  }

  async function loadDoctors() {
    if (!grid) return;

    grid.textContent = "Đang tải danh sách bác sĩ...";
    if (count) count.textContent = "Đang tải...";

    try {
      const result = await getJSON(`${API}/bac-si`);

      if (result.status !== "success" ||
          !Array.isArray(result.data)) {
        throw new Error("Dữ liệu bác sĩ không hợp lệ.");
      }

      doctors = result.data
        .filter(d => d.active === true)
        .map(normalizeDoctor);

      renderSpecialties();
      renderDoctors();
    } catch (error) {
      console.error(error);
      grid.replaceChildren();
      if (count) count.textContent = "Không tải được";
      if (empty) {
        empty.style.display = "block";
        const p = empty.querySelector("p");
        if (p) p.textContent = "Không kết nối được Backend bác sĩ.";
      }
    }
  }

  function renderSpecialties() {
    if (!filter) return;

    const old = filter.value;
    const list = [...new Set(
      doctors.map(d => d.specialty)
    )].sort((a, b) => a.localeCompare(b, "vi"));

    filter.replaceChildren(
      new Option("Tất cả chuyên khoa", "")
    );

    list.forEach(name => {
      filter.add(new Option(name, name));
    });

    if (list.includes(old)) filter.value = old;
  }

  function createText(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    el.textContent = text;
    return el;
  }

  function renderDoctors() {
    if (!grid) return;

    const keyword = (search?.value || "")
      .trim().toLocaleLowerCase("vi");
    const specialty = filter?.value || "";

    const visible = doctors.filter(d =>
      d.name.toLocaleLowerCase("vi").includes(keyword) &&
      (!specialty || d.specialty === specialty)
    );

    grid.replaceChildren();

    for (const doctor of visible) {
      const card = createText("article", "doctor-card", "");
      const pic = createText("div", "doctor-avatar",
        avatar(doctor.name));

      const info = createText("div", "doctor-info", "");
      info.append(
        createText("span", "doctor-status active",
          "Đang làm việc"),
        createText("h3", "doctor-name", doctor.name),
        createText("p", "doctor-specialty", doctor.specialty),
        createText("p", "doctor-room", doctor.room),
        createText("p", "doctor-experience",
          "Kinh nghiệm: " + doctor.experience)
      );

      const actions = createText("div", "doctor-actions", "");

      const view = createText(
        "button", "outline-btn view-doctor", "Xem thông tin"
      );
      view.type = "button";
      view.addEventListener("click", () =>
        openModal(doctor.id));

      const book = createText(
        "button", "primary-btn book-doctor", "Đặt lịch"
      );
      book.type = "button";
      book.addEventListener("click", () =>
        bookDoctor(doctor.id));

      actions.append(view, book);
      info.appendChild(actions);
      card.append(pic, info);
      grid.appendChild(card);
    }

    if (count) count.textContent = visible.length + " bác sĩ";
    if (empty) {
      empty.style.display = visible.length ? "none" : "block";
    }

    if (window.lucide) lucide.createIcons();
  }

  function setText(id, text) {
    const el = $(id);
    if (el) el.textContent = text;
  }

  function openModal(id) {
    const doctor = doctors.find(d =>
      String(d.id) === String(id));

    if (!doctor || !modal) return;

    selectedDoctor = doctor;
    doctorServices = [];
    requestCounter++;

    setText("modalAvatar", avatar(doctor.name));
    setText("modalDoctorName", doctor.name);
    setText("modalSpecialty", doctor.specialty);
    setText("modalDegree", doctor.degree);
    setText("modalExperience", doctor.experience);
    setText("modalSkills", doctor.skills);
    setText("modalDescription", doctor.description);
    setText("modalWorkplace", doctor.workplace || "Chưa cập nhật");
    setText("modalPhone", doctor.phone || "Chưa cập nhật");
    setText("modalEmail", doctor.email || "Chưa cập nhật");

    const desc = $("modalDescription");
    if (desc) desc.style.whiteSpace = "pre-line";

    modal.classList.add("show");
    document.body.classList.add("doctor-modal-open");

    loadDoctorServices(doctor.id);
  }

  async function loadDoctorServices(doctorId) {
    if (!servicesBox) return;

    const requestId = ++requestCounter;
    servicesBox.replaceChildren(
      createText("p", "mc-service-message",
        "Đang tải dịch vụ từ SQL Server...")
    );

    if (bookBtn) {
      bookBtn.disabled = true;
      bookBtn.textContent = "Đang tải dịch vụ...";
    }

    try {
      if (!assignments) {
        const result = await getJSON(
          `${API}/phan-cong-dich-vu`
        );

        if (result.status !== "success" ||
            !Array.isArray(result.data)) {
          throw new Error("Danh sách phân công không hợp lệ.");
        }

        assignments = result.data;
      }

      if (requestId !== requestCounter) return;

      doctorServices = assignments.filter(item =>
        String(item.doctor_id) === String(doctorId) &&
        Number(item.duration_minutes) === 30
      );

      servicesBox.replaceChildren();

      if (!doctorServices.length) {
        servicesBox.appendChild(
          createText("p", "mc-service-message",
            "Bác sĩ chưa có dịch vụ được phân công để đặt trực tuyến.")
        );
        if (bookBtn) {
          bookBtn.disabled = true;
          bookBtn.textContent = "Chưa có dịch vụ đặt trực tuyến";
        }
        return;
      }

      for (const service of doctorServices) {
        const row = createText("article", "mc-service-row", "");
        const details = document.createElement("div");

        details.append(
          createText("h4", "", service.name),
          createText("small", "",
            `DV-${String(service.id).padStart(3, "0")} · ` +
            `${service.duration_minutes} phút`)
        );

        const actions = createText(
          "div", "mc-service-action", ""
        );

        const price = createText(
          "span", "mc-service-price", money(service.price)
        );

        const button = createText(
          "button", "mc-service-book", "Đặt dịch vụ này"
        );
        button.type = "button";
        button.addEventListener("click", () =>
          bookDoctor(doctorId, service.id));

        actions.append(price, button);
        row.append(details, actions);
        servicesBox.appendChild(row);
      }

      if (bookBtn) {
        bookBtn.disabled = false;
        bookBtn.textContent = "Chọn dịch vụ đặt lịch";
      }
    } catch (error) {
      if (requestId !== requestCounter) return;
      console.error(error);

      servicesBox.replaceChildren(
        createText("p", "mc-service-message",
          "Chưa tải được dịch vụ. Kiểm tra API /api/phan-cong-dich-vu.")
      );

      if (bookBtn) {
        bookBtn.disabled = true;
        bookBtn.textContent = "Chưa thể đặt dịch vụ";
      }
    }
  }

  function bookDoctor(id, serviceId = null) {
    const doctor = doctors.find(d =>
      String(d.id) === String(id));

    if (!doctor) return;

    if (serviceId !== null) {
      const assigned = doctorServices.some(s =>
        String(s.id) === String(serviceId) &&
        String(s.doctor_id) === String(id));

      if (!assigned) {
        alert("Bác sĩ chưa được phân công dịch vụ này.");
        return;
      }
    }

    localStorage.setItem("selectedDoctor", doctor.name);
    localStorage.setItem("selectedSpecialty", doctor.specialty);
    localStorage.setItem("selectedRoom", doctor.room);
    localStorage.setItem("selectedDoctorId", String(doctor.id));

    if (serviceId !== null) {
      localStorage.setItem("selectedServiceId", String(serviceId));
    } else {
      localStorage.removeItem("selectedServiceId");
    }

    window.location.href = "dat-lich.html";
  }

  function closeModal() {
    if (!modal) return;
    requestCounter++;
    modal.classList.remove("show");
    document.body.classList.remove("doctor-modal-open");
  }

  searchBtn?.addEventListener("click", renderDoctors);
  search?.addEventListener("input", renderDoctors);
  filter?.addEventListener("change", renderDoctors);

  document.querySelectorAll(".specialty-card")
    .forEach(card => {
      card.addEventListener("click", () => {
        const specialty = card.dataset.specialty;
        if (filter) filter.value = specialty;
        if (search) search.value = "";
        renderDoctors();
        $("doctor-list")?.scrollIntoView({
          behavior: "smooth"
        });
      });
    });

  closeBtn?.addEventListener("click", closeModal);

  modal?.addEventListener("click", e => {
    if (e.target === modal) closeModal();
  });

  document.addEventListener("keydown", e => {
    if (e.key === "Escape") closeModal();
  });

  bookBtn?.addEventListener("click", () => {
    if (!selectedDoctor) return;

    if (doctorServices.length === 1) {
      bookDoctor(selectedDoctor.id, doctorServices[0].id);
    } else {
      servicesBox?.scrollIntoView({
        behavior: "smooth",
        block: "nearest"
      });
    }
  });

  loadDoctors();
});
