
/*
 * MEDICARE - LỄ TÂN
 * KẾT NỐI API FLASK + SQL SERVER
 *
 * Không dùng dữ liệu DEMO.
 * Lễ tân chỉ được:
 * - Xem lịch hẹn
 * - Đặt lịch tại quầy
 * - Xác nhận lịch
 * - Check-in bệnh nhân
 *
 * KHÔNG được hủy hoặc duyệt hủy lịch.
 */

(() => {
  'use strict';

  // ==================================================
  // 1. CẤU HÌNH VÀ HÀM DÙNG CHUNG
  // ==================================================

  const $ = id => document.getElementById(id);

  const esc = v =>
    String(v ?? '').replace(/[&<>"']/g, c => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    }[c]));

  const money = n =>
    n == null
      ? '—'
      : Number(n).toLocaleString('vi-VN') + ' đ';

  const localDate = () => {
    const d = new Date();

    return (
      `${d.getFullYear()}-` +
      `${String(d.getMonth() + 1).padStart(2, '0')}-` +
      `${String(d.getDate()).padStart(2, '0')}`
    );
  };

  const today = localDate();

  const viDate = s =>
    s && /^\d{4}-\d{2}-\d{2}$/.test(s)
      ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`
      : (s || '—');

  const phoneDisplay = s =>
    String(s || '').replace(
      /^(\d{3})\d+(\d{3})$/,
      '$1•••$2'
    );

  const csrf =
    document.querySelector(
      'meta[name="reception-csrf"]'
    )?.content || '';

  const API = '/le-tan/api';

  // ==================================================
  // 2. DỮ LIỆU LẤY TỪ API
  // ==================================================

  const state = {
    specialties: [],
    doctors: [],
    services: [],
    appointments: [],
    shifts: []
  };

  const doctorById = id =>
    state.doctors.find(x => x.id === Number(id));

  const serviceById = id =>
    state.services.find(x => x.id === Number(id));

  const statusNames = {
    pending: 'Chờ xác nhận',
    confirmed: 'Đã xác nhận',
    checkedin: 'Đã check-in',
    inprogress: 'Đang khám',
    completed: 'Đã hoàn tất',
    cancelled: 'Đã hủy',
    noshow: 'Không đến',
    unknown: 'Trạng thái khác'
  };

  const isActive = a =>
    !['cancelled', 'completed', 'noshow'].includes(
      a.status
    );

  const badge = s => `
    <span class="r-badge ${esc(s)}">
      ${esc(statusNames[s] || s)}
    </span>
  `;

  const emptyRow = (
    cols,
    msg = 'Không có dữ liệu phù hợp.'
  ) => `
    <tr>
      <td colspan="${cols}" class="empty-text">
        ${esc(msg)}
      </td>
    </tr>
  `;

  // ==================================================
  // 3. THÔNG BÁO
  // ==================================================

  let toastTimer;

  function toast(message) {
    const el = $('toast');

    el.textContent = message;
    el.classList.add('show');

    clearTimeout(toastTimer);

    toastTimer = setTimeout(() => {
      el.classList.remove('show');
    }, 4000);
  }

  // ==================================================
  // 4. GỌI API BACKEND LỄ TÂN
  // ==================================================

  async function api(path, options = {}) {
    const isWrite = Boolean(
      options.method && options.method !== 'GET'
    );

    const response = await fetch(API + path, {
      credentials: 'same-origin',
      cache: 'no-store',
      ...options,

      headers: {
        ...(isWrite
          ? {
              'Content-Type': 'application/json',
              'X-Reception-CSRF': csrf
            }
          : {}),

        ...(options.headers || {})
      }
    });

    if (response.status === 401) {
      location.href = '/le-tan/login';

      throw new Error(
        'Phiên đăng nhập đã hết hạn.'
      );
    }

    let result;

    try {
      result = await response.json();
    } catch {
      throw new Error(
        'Máy chủ không trả dữ liệu JSON hợp lệ.'
      );
    }

    if (
      !response.ok ||
      result.success === false
    ) {
      throw new Error(
        result.message ||
        `API lỗi (${response.status}).`
      );
    }

    return result;
  }

  // ==================================================
  // 5. NÚT THAO TÁC THEO TRẠNG THÁI
  // ==================================================
function canMarkNoshow(a) {
    if (a.status !== 'confirmed' || a.checkedIn) {
        return false;
    }

    const start = new Date(
        `${a.date}T${String(a.time).slice(0, 5)}:00`
    );

    return Number.isFinite(start.getTime()) &&
        Date.now() >= start.getTime() + 30 * 60 * 1000;
}

  function actionButtons(a) {
    let out = `
      <button
        class="r-action"
        data-action="detail"
        data-id="${esc(a.id)}"
      >
        Chi tiết
      </button>
    `;

    if (a.status === 'pending') {
      out += `
        <button
          class="r-action primary"
          data-action="confirm"
          data-id="${esc(a.id)}"
        >
          Xác nhận
        </button>
      `;
    }

    if (
      a.status === 'confirmed' &&
      a.date === today
    ) {
      out += `
        <button
          class="r-action primary"
          data-action="checkin"
          data-id="${esc(a.id)}"
        >
          Check-in
        </button>
      `;
    }

    if (canMarkNoshow(a)) {
    out += `
        <button
            class="r-action"
            style="color:#b91c1c;border-color:#fecaca;"
            data-action="noshow"
            data-id="${esc(a.id)}"
        >
            Không đến
        </button>
    `;
}

return `<div class="r-actions">${out}</div>`;
  }

  // ==================================================
  // 6. THỐNG KÊ TỔNG QUAN
  // ==================================================

  function renderStats() {
    const all = state.appointments;

    const daily = all.filter(
      a =>
        a.date === today &&
        a.status !== 'cancelled'
    );

    $('statToday').textContent =
      daily.length;
      $('statNoshow').textContent =
    daily.filter(
        a => a.status === 'noshow'
    ).length;

    $('statPending').textContent =
      daily.filter(
        a => a.status === 'pending'
      ).length;

    $('statChecked').textContent =
      daily.filter(
        a =>
          a.checkedIn ||
          ['inprogress', 'completed'].includes(
            a.status
          )
      ).length;

    $('statQueue').textContent =
      daily.filter(
        a => a.status === 'checkedin'
      ).length;

    const pending = all.filter(
      a => a.status === 'pending'
    ).length;

    $('navPending').textContent = pending;
    $('navPending').hidden = pending === 0;
  }

  // ==================================================
  // 7. BẢNG DASHBOARD
  // ==================================================

  function dashboardRow(a) {
    const d = doctorById(a.doctorId) || {};

    return `
      <tr>
        <td>
          <strong>${esc(a.id)}</strong>
        </td>

        <td>
          <strong>${esc(a.patient)}</strong>
          <small>
            ${esc(phoneDisplay(a.phone))}
          </small>
        </td>

        <td>
          <strong>${esc(a.time)}</strong>
          <small>${viDate(a.date)}</small>
        </td>

        <td>
          <strong>
            ${esc(a.doctorName || d.name || '—')}
          </strong>

          <small>
            ${esc(a.room || d.room || '—')}
          </small>
        </td>

        <td>${badge(a.status)}</td>

        <td>${actionButtons(a)}</td>
      </tr>
    `;
  }

  function renderDashboard() {
    const list = state.appointments
      .filter(a => a.date === today)
      .sort(
        (a, b) => a.time.localeCompare(b.time)
      );

    $('dashboardRows').innerHTML = list.length
      ? list.map(dashboardRow).join('')
      : emptyRow(
          6,
          'Hôm nay chưa có lịch hẹn.'
        );

    renderStats();
  }

  // ==================================================
  // 8. QUẢN LÝ LỊCH HẸN
  // ==================================================

  function renderAppointments() {
    const q = $('appointmentSearch')
      .value.trim()
      .toLocaleLowerCase('vi');

    const filter = $('appointmentStatus').value;
    const day = $('appointmentDate').value;

    const list = state.appointments.filter(a => {
      const target = `
        ${a.id}
        ${a.patient_code || ''}
        ${a.patient}
        ${a.phone}
        ${a.doctorName}
      `.toLocaleLowerCase('vi');

      return (
        (!q || target.includes(q)) &&
        (
          filter === 'all' ||
          a.status === filter
        ) &&
        (!day || a.date === day)
      );
    }).sort(
      (a, b) =>
        b.date.localeCompare(a.date) ||
        a.time.localeCompare(b.time)
    );

    $('appointmentRows').innerHTML = list.length
      ? list.map(a => `
          <tr>
            <td>
              <strong>${esc(a.id)}</strong>
            </td>

          <td>
            <strong>${esc(a.patient)}</strong>
            <small>${esc(a.patient_code || 'Chưa liên kết')}</small>
            <small>
              ${esc(phoneDisplay(a.phone))}
          </small>
          </td>

            <td>
              <strong>${esc(viDate(a.date))}</strong>
              <small>${esc(a.time)}</small>
            </td>

            <td>
              <strong>
                ${esc(a.doctorName || '—')}
              </strong>

              <small>
                ${esc(
                  a.serviceName ||
                  'Lịch cũ chưa có dịch vụ'
                )}
              </small>
            </td>

            <td>${esc(a.room || '—')}</td>

          <td>
            <strong>${esc(money(a.fee))}</strong>
        </td>

          <td>${badge(a.status)}</td>

          <td>${actionButtons(a)}</td>
          </tr>
        `).join('')
      : emptyRow(8);
  }

  // ==================================================
  // 9. CHECK-IN BỆNH NHÂN
  // ==================================================

  function renderCheckin() {
    const q = $('checkinSearch')
      .value.trim()
      .toLocaleLowerCase('vi');

    const list = state.appointments.filter(
      a =>
        a.date === today &&
        a.status !== 'cancelled' &&
        (
          !q ||
          `${a.id} ${a.patient} ${a.phone}`
            .toLocaleLowerCase('vi')
            .includes(q)
        )
    ).sort(
      (a, b) => a.time.localeCompare(b.time)
    );

    $('checkinRows').innerHTML = list.length
      ? list.map(a => `
          <tr>
            <td>
              <strong>${esc(a.id)}</strong>
            </td>

            <td>
              <strong>${esc(a.patient)}</strong>
              <small>
                ${esc(phoneDisplay(a.phone))}
              </small>
            </td>

            <td>${esc(a.time)}</td>

            <td>
              ${esc(a.doctorName || '—')}
            </td>

            <td>
              <strong>${esc(a.room || '—')}</strong>
            </td>

            <td>${badge(a.status)}</td>

            <td>
              ${
                a.status === 'pending'
                  ? `
                    <button
                      class="r-action primary"
                      data-action="confirm"
                      data-id="${esc(a.id)}"
                    >
                      Xác nhận trước
                    </button>
                  `
                  : a.status === 'confirmed'
                    ? `
                      <button
                        class="r-action primary"
                        data-action="checkin"
                        data-id="${esc(a.id)}"
                      >
                        Check-in
                      </button>
                    `
                    : '—'
              }
            </td>
          </tr>
        `).join('')
      : emptyRow(
          7,
          'Không có lịch hôm nay phù hợp.'
        );
  }

  // ==================================================
  // 10. TRA CỨU BỆNH NHÂN
  // ==================================================

  function renderPatients() {
    const q = $('patientSearch')
      .value.trim()
      .toLocaleLowerCase('vi');

    const groups = new Map();

  for (const a of state.appointments) {
    const key = a.patient_id
        ? `BN-${a.patient_id}`
        : `legacy-${a.appointment_id}`;

    if (!groups.has(key)) {
        groups.set(key, {
          name: a.patient,
          phone: a.phone,
          patientCode: a.patient_code || 'Chưa liên kết',
          searchKey: a.patient_id
            ? a.patient_code
            : a.id,
          items: []
        });

      }

      groups.get(key).items.push(a);
    }

    const list = [...groups.values()].filter(
      p =>
        `${p.patientCode} ${p.name} ${p.phone}`
          .toLocaleLowerCase('vi')
          .includes(q)
    );

    $('patientRows').innerHTML = list.length
      ? list.map(p => {
          const next = p.items
            .filter(
              a =>
                a.date >= today &&
                isActive(a)
            )
            .sort(
              (a, b) =>
                a.date.localeCompare(b.date)
            )[0];

          return `
            <tr>
              <td>
                <strong>${esc(p.name)}</strong>
                <small>
                  ${esc(p.patientCode)}
                </small>
              </td>

              <td>
                ${esc(phoneDisplay(p.phone))}
              </td>

              <td>
                ${p.items.length} lịch
              </td>

              <td>
                ${
                  next
                    ? `${viDate(next.date)} · ${esc(next.time)}`
                    : 'Không có'
                }
              </td>

              <td>
                <button
                  class="r-action"
                  data-action="patient"
                  data-patient-key="${esc(p.searchKey)}"
                >
                  Xem lịch
                </button>
              </td>
            </tr>
          `;
        }).join('')
      : emptyRow(5);
  }

  // ==================================================
  // 11. LỊCH LÀM VIỆC BÁC SĨ
  // ==================================================

  function renderSchedule() {
    $('doctorSchedule').innerHTML =
      state.shifts.length
        ? state.shifts.map(s => `
            <article class="doctor-card">
              <div class="doctor-avatar">
                BS
              </div>

              <strong>${esc(s.doctor)}</strong>

              <small>
                ${esc(s.specialty)}
              </small>

              <div class="doctor-tags">
                <span>
                  ${esc(s.room || '—')}
                </span>

                <span>
                  ${esc(s.start)}–${esc(s.end)}
                </span>

                <span>
                  ${s.booked}/${s.capacity} lượt
                </span>
              </div>

              <small>
                ${Math.max(
                  0,
                  s.capacity - s.booked
                )} lượt còn trong ca
              </small>
            </article>
          `).join('')
        : `
          <div class="empty-text">
            Không có ca làm việc đang mở
            trong ngày này.
          </div>
        `;
  }

  // ==================================================
  // 12. HÀNG ĐỢI KHÁM
  // ==================================================

  function renderQueue() {
    const doc = $('queueDoctor').value;

    const list = state.appointments.filter(
      a =>
        a.date === today &&
        [
          'checkedin',
          'inprogress',
          'completed'
        ].includes(a.status) &&
        (
          doc === 'all' ||
          Number(doc) === a.doctorId
        )
    ).sort(
      (a, b) =>
        a.time.localeCompare(b.time)
    );

    $('queueRows').innerHTML = list.length
      ? list.map((a, i) => `
          <tr>
            <td>
              <strong>${i + 1}</strong>
            </td>

            <td>${esc(a.id)}</td>

            <td>
              <strong>${esc(a.patient)}</strong>
            </td>

            <td>
              <strong>${esc(a.doctorName)}</strong>
              <small>${esc(a.room || '—')}</small>
            </td>

            <td>${esc(a.time)}</td>

            <td>${badge(a.status)}</td>
          </tr>
        `).join('')
      : emptyRow(
          6,
          'Chưa có bệnh nhân trong hàng đợi.'
        );
  }

  // ==================================================
  // 13. THÔNG BÁO VÀ YÊU CẦU HỦY
  // ==================================================

let cancelLoading = false;

async function renderNotifications() {
    const n = state.appointments.filter(
        a => a.status === 'pending'
    ).length;

    $('activityFeed').innerHTML = `
        <div class="activity-row">
            <div>
                <strong>
                    ${n} lịch đang chờ xác nhận
                </strong>
                <small>
                    Lễ tân có thể xác nhận lịch hợp lệ
                    và tiếp nhận bệnh nhân.
                </small>
            </div>
        </div>
    `;

    if (cancelLoading) return;

    cancelLoading = true;

    try {
        const data = await api('/cancel-requests');
        const list = data.requests || [];

        const statuses = {
            PENDING: {
                label: 'Chờ duyệt hủy',
                css: 'pending'
            },
            APPROVED: {
                label: 'Đã duyệt hủy',
                css: 'confirmed'
            },
            REJECTED: {
                label: 'Từ chối hủy',
                css: 'cancelled'
            }
        };

        $('cancelRequests').innerHTML = list.length
            ? list.map(r => {
                const status = statuses[r.status] || {
                    label: r.status,
                    css: 'unknown'
                };

                return `
                    <div style="
                        border-bottom:1px solid #e5ecec;
                        padding:18px 20px;
                        line-height:1.8;
                    ">
                        <div style="
                            display:flex;
                            justify-content:space-between;
                            align-items:center;
                            gap:10px;
                            flex-wrap:wrap;
                        ">
                            <strong>${esc(r.code)}</strong>

                            <span class="r-badge ${status.css}">
                                ${esc(status.label)}
                            </span>
                        </div>

                        <div>
                            <strong>
                                ${esc(r.patient)}
                            </strong>
                        </div>

                        <div style="color:#647b80">
                            ${esc(r.doctor)}
                        </div>

                        <div style="color:#647b80">
                            ${esc(viDate(r.date))}
                            · ${esc(r.time)}
                        </div>

                        <div style="margin-top:8px">
                            <strong>Lý do yêu cầu:</strong>
                            ${esc(r.reason)}
                        </div>

                        <div style="
                            color:#829396;
                            font-size:12px;
                        ">
                            Gửi lúc: ${esc(r.created_at)}
                        </div>

                        ${r.admin_reason ? `
                            <div style="
                                margin-top:10px;
                                background:#f0f8f6;
                                padding:12px;
                                border-radius:9px;
                            ">
                                <strong>Phản hồi Admin:</strong>

                                <div>
                                    ${esc(r.admin_reason)}
                                </div>

                                <small>
                                    ${esc(r.processed_at)}
                                </small>
                            </div>
                        ` : `
                            <div style="
                                color:#a17620;
                                margin-top:8px;
                            ">
                                Đang chờ Admin xử lý.
                            </div>
                        `}
                    </div>
                `;
            }).join('')
            : `
                <div class="empty-text">
                    Chưa có yêu cầu hủy lịch nào.
                </div>
            `;

    } catch (error) {
        $('cancelRequests').textContent =
            'Không tải được yêu cầu hủy: ' + error.message;

    } finally {
        cancelLoading = false;
    }
}


  // ==================================================
  // 14. CẬP NHẬT TOÀN BỘ GIAO DIỆN
  // ==================================================

  function renderAll() {
    renderDashboard();
    renderAppointments();
    renderCheckin();
    renderPatients();
    renderSchedule();
    renderQueue();
    renderNotifications();
  }

  // ==================================================
  // 15. ĐỌC DỮ LIỆU THẬT TỪ SQL
  // ==================================================

  async function refresh() {
    const data = await api('/bootstrap');

    state.specialties = data.specialties || [];
    state.doctors = data.doctors || [];
    state.services = data.services || [];
    state.appointments = data.appointments || [];

    fillSelect(
      $('bookSpecialty'),
      state.specialties.map(s => ({
        value: s.id,
        label: s.name
      })),
      'Chọn chuyên khoa'
    );

    $('queueDoctor').innerHTML = `
      <option value="all">
        Tất cả bác sĩ
      </option>
    ` + state.doctors.map(d => `
      <option value="${d.id}">
        ${esc(d.name)}
      </option>
    `).join('');

    renderAll();
  }

  // ==================================================
  // 16. ĐỌC LỊCH LÀM VIỆC TỪ SQL
  // ==================================================

  async function loadSchedule() {
    $('doctorSchedule').innerHTML = `
      <div class="empty-text">
        Đang tải lịch làm việc...
      </div>
    `;

    try {
      const day =
        $('scheduleDate').value || today;

      const data = await api(
        '/schedule?date=' +
        encodeURIComponent(day)
      );

      state.shifts = data.shifts || [];

      renderSchedule();
    } catch (e) {
      $('doctorSchedule').textContent =
        e.message;

      toast(e.message);
    }
  }

  // ==================================================
  // 17. TRA CỨU NHANH
  // ==================================================

  function findBooking(term) {
    const q = term.trim()
      .toLocaleLowerCase('vi');

    if (!q) return null;

    return state.appointments.find(
      a =>
        a.id.toLocaleLowerCase('vi') === q ||
        a.phone === term.trim()
    ) || state.appointments.find(
      a =>
        a.patient
          .toLocaleLowerCase('vi')
          .includes(q)
    );
  }

  function renderQuick(a) {
    $('quickResult').innerHTML = a
      ? `
        <div class="quick-card">
          <strong>
            ${esc(a.id)} · ${esc(a.patient)}
          </strong>

          <small>
            ${esc(a.time)} ·
            ${viDate(a.date)} ·
            ${esc(a.doctorName)}
          </small>

          <small>
            Phòng: ${esc(a.room || '—')}
          </small>

          <div>${badge(a.status)}</div>

          ${actionButtons(a)}
        </div>
      `
      : `
        <div class="welcome-note">
          Không tìm thấy lịch trong dữ liệu
          được tải.
        </div>
      `;
  }

  // ==================================================
  // 18. XEM CHI TIẾT LỊCH HẸN
  // ==================================================

  function detail(a) {
    const rows = [
      ['Mã lịch', a.id],

      ['Bệnh nhân', a.patient],

      [
        'Điện thoại',
        phoneDisplay(a.phone)
      ],

      [
        'Chuyên khoa',
        a.specialty || '—'
      ],

      [
        'Dịch vụ',
        a.serviceName ||
        'Lịch cũ chưa có dịch vụ'
      ],

      [
        'Bác sĩ',
        a.doctorName || '—'
      ],

      [
        'Ngày / giờ',
        `${viDate(a.date)} · ${a.time}`
      ],

      [
        'Phòng bác sĩ',
        a.room || '—'
      ],

      [
        'Giá tại thời điểm đặt',
        money(a.fee)
      ],

      [
        'Trạng thái',
        statusNames[a.status] || a.dbStatus
      ],

      [
        'Tiếp nhận',
        a.checkedIn
          ? 'Đã check-in'
          : 'Chưa check-in'
      ]
    ];

    $('modalBody').innerHTML = rows.map(
      ([k, v]) => `
        <div class="r-modal-row">
          <span>${esc(k)}</span>
          <strong>${esc(v)}</strong>
        </div>
      `
    ).join('');

    $('detailModal').hidden = false;
  }

  // ==================================================
  // 19. CHUYỂN TRANG TRONG SIDEBAR
  // ==================================================

  const pageNames = {
    dashboard: 'Tổng quan',
    appointments: 'Quản lý lịch hẹn',
    book: 'Đặt lịch tại quầy',
    checkin: 'Tiếp nhận / Check-in',
    patients: 'Tra cứu bệnh nhân',
    schedule: 'Lịch làm việc bác sĩ',
    queue: 'Hàng đợi khám',
    notifications: 'Thông báo & yêu cầu'
  };

  function go(page) {
    if (!pageNames[page]) {
      page = 'dashboard';
    }

    document.querySelectorAll(
      '.r-view'
    ).forEach(el => {
      el.hidden =
        el.dataset.page !== page;
    });

    document.querySelectorAll(
      '#sideNav [data-view]'
    ).forEach(el => {
      el.classList.toggle(
        'active',
        el.dataset.view === page
      );
    });

    $('breadcrumb').textContent =
      pageNames[page];

    $('sidebar').classList.remove('open');

    if (location.hash !== `#${page}`) {
      history.replaceState(
        null,
        '',
        `#${page}`
      );
    }

    if (page === 'schedule') {
      loadSchedule();
    }
    if (page === 'notifications') renderNotifications();

    window.scrollTo({
      top: 0,
      behavior: 'instant'
    });
  }

  // ==================================================
  // 20. FORM ĐẶT LỊCH TẠI QUẦY
  // ==================================================

  const selectedService = () =>
    serviceById($('bookService').value);

  const selectedDoctor = () =>
    doctorById($('bookDoctor').value);

  function fillSelect(el, items, label) {
    el.innerHTML = `
      <option value="">
        ${esc(label)}
      </option>
    ` + items.map(x => `
      <option value="${esc(x.value)}">
        ${esc(x.label)}
      </option>
    `).join('');

    el.disabled = !items.length;
  }

  function onSpecialtyChange() {
    const id =
      Number($('bookSpecialty').value);

    const options = state.services
      .filter(
        s => s.specialty_id === id
      )
      .map(s => ({
        value: s.id,
        label: s.name
      }));

    fillSelect(
      $('bookService'),
      options,
      'Chọn dịch vụ'
    );

    fillSelect(
      $('bookDoctor'),
      [],
      'Chọn dịch vụ trước'
    );

    fillSelect(
      $('bookTime'),
      [],
      'Chọn bác sĩ và ngày trước'
    );

    renderPrice();
  }

  function onServiceChange() {
    const s = selectedService();

    const options = s
      ? state.doctors
          .filter(
            d => s.doctorIds.includes(d.id)
          )
          .map(d => ({
            value: d.id,
            label: d.name
          }))
      : [];

    fillSelect(
      $('bookDoctor'),
      options,
      'Chọn bác sĩ phụ trách'
    );

    fillSelect(
      $('bookTime'),
      [],
      'Chọn bác sĩ và ngày trước'
    );

    renderPrice();
  }

  function renderPrice() {
    const s = selectedService();
    const d = selectedDoctor();

    $('bookPrice').textContent = s
      ? money(s.price)
      : '—';

    $('priceServiceNote').textContent = s
      ? s.name
      : 'Chọn dịch vụ để xem phí khám.';

    $('bookDuration').textContent = s
      ? `${s.duration} phút`
      : '—';

    $('bookDoctorSummary').textContent =
      d?.name || '—';

    $('bookRoom').textContent =
      d?.room || '—';
  }

  // ==================================================
  // 21. TẢI KHUNG GIỜ CÒN TRỐNG
  // ==================================================

  let slotGeneration = 0;

  async function onBookingSlotParams() {
    const generation = ++slotGeneration;

    const d = selectedDoctor();
    const day = $('bookDate').value;

    fillSelect(
      $('bookTime'),
      [],
      'Đang tải giờ khám...'
    );

    renderPrice();

    if (
      !d ||
      !day ||
      day < localDate()
    ) {
      fillSelect(
        $('bookTime'),
        [],
        'Chọn bác sĩ và ngày hợp lệ'
      );

      return;
    }

    try {
      const data = await api(
        `/slots?doctor_id=${d.id}` +
        `&date=${encodeURIComponent(day)}`
      );

      if (generation !== slotGeneration) {
        return;
      }

      const opts = (data.slots || [])
        .filter(s => s.available)
        .map(s => ({
          value: s.time,
          label: `${s.time} – ${s.end}`
        }));

      fillSelect(
        $('bookTime'),
        opts,
        opts.length
          ? 'Chọn khung giờ còn trống'
          : 'Không còn giờ hợp lệ'
      );
    } catch (e) {
      if (generation === slotGeneration) {
        fillSelect(
          $('bookTime'),
          [],
          'Không tải được giờ khám'
        );
      }

      toast(e.message);
    }
  }

  // ==================================================
  // 22. TẠO LỊCH HẸN THẬT VÀO SQL SERVER
  // ==================================================

  async function submitBooking(event) {
    event.preventDefault();

    const form = event.currentTarget;
    const s = selectedService();
    const d = selectedDoctor();
    const payload = {
    patient_id: $('bookPatientId').value
        ? Number($('bookPatientId').value)
        : null,

    patient: form.elements
        .namedItem('patient')
        .value.trim(),

    phone: form.elements
        .namedItem('phone')
        .value.trim(),

      note: form.elements
        .namedItem('note')
        .value.trim(),

      service_id: s?.id,
      doctor_id: d?.id,

      date: $('bookDate').value,
      time: $('bookTime').value
    };

    if (
      !s ||
      !d ||
      !s.doctorIds.includes(d.id) ||
      !payload.time
    ) {
      toast(
        'Chọn đầy đủ chuyên khoa, dịch vụ, ' +
        'bác sĩ và giờ trống.'
      );

      return;
    }

    const button = form.querySelector(
      'button[type="submit"]'
    );

    button.disabled = true;

    try {
      const data = await api(
        '/appointments',
        {
          method: 'POST',
          body: JSON.stringify(payload)
        }
      );

      toast(
        `${data.code} - ${data.patient_code} đã lưu thành công.`
      );

      form.reset();

      $('bookDate').value = localDate();

      await refresh();

      onSpecialtyChange();

      go('appointments');
    } catch (e) {
      toast(e.message);
    } finally {
      button.disabled = false;
    }
  }

  // ==================================================
  // 23. XÁC NHẬN VÀ CHECK-IN
  // ==================================================

  async function actOnAppointment(
    a,
    action,
    button
  ) {
    const verb = action === 'confirm'
    ? 'xác nhận'
    : action === 'noshow'
        ? 'đánh dấu không đến cho'
        : 'check-in';

    if (
      !window.confirm(
        `Bạn muốn ${verb} lịch ${a.id} ` +
        `của ${a.patient}?`
      )
    ) {
      return;
    }

    button.disabled = true;

    try {
      const data = await api(
        `/appointments/${a.appointment_id}/${action}`,
        {
          method: 'POST',
          body: '{}'
        }
      );

      toast(
        data.message ||
        'Thao tác thành công.'
      );

      await refresh();
    } catch (e) {
      toast(e.message);
    } finally {
      button.disabled = false;
    }
  }

  // ==================================================
// TÌM VÀ CHỌN BỆNH NHÂN ĐÃ CÓ HỒ SƠ
// ==================================================

function initBookingPatientSearch() {
    const form = $('bookForm');
    const search = $('bookPatientSearch');
    const patientId = $('bookPatientId');
    const results = $('bookPatientResults');
    const selected = $('bookPatientSelected');

    const nameInput = form.elements.namedItem('patient');
    const phoneInput = form.elements.namedItem('phone');

    let searchVersion = 0;

    function normalize(value) {
        return String(value || '')
            .toLowerCase()
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .replace(/đ/g, 'd')
            .trim();
    }

    function clearSelection() {
        if (patientId.value) {
            nameInput.value = '';
            phoneInput.value = '';
        }

        patientId.value = '';
        nameInput.readOnly = false;
        phoneInput.readOnly = false;

        selected.textContent = '';
        selected.hidden = true;
    }

    function selectPatient(p) {
        searchVersion++;

        patientId.value = p.patient_id;
        nameInput.value = p.name || '';
        phoneInput.value = p.phone || '';

        nameInput.readOnly = true;
        phoneInput.readOnly = true;

        search.value = `${p.id} - ${p.name}`;

        selected.textContent =
            `✓ Đã chọn bệnh nhân: ${p.id} - ${p.name}`;

        selected.hidden = false;
        results.hidden = true;
        results.replaceChildren();
    }

    search.addEventListener('input', async () => {
        const version = ++searchVersion;

        clearSelection();

        const keyword = normalize(search.value);

        results.replaceChildren();
        results.hidden = true;

        if (!keyword) return;

        try {
            const data = await api('/patients');

            if (version !== searchVersion) return;

            const patients = data.patients || [];

            const matches = patients.filter(p =>
                normalize(p.name).includes(keyword) ||
                normalize(p.id).includes(keyword) ||
                normalize(p.phone).includes(keyword)
            );

            results.hidden = false;

            if (!matches.length) {
                results.textContent =
                    'Không tìm thấy bệnh nhân phù hợp.';
                return;
            }

            matches.forEach(p => {
                const button = document.createElement('button');
                button.type = 'button';

                const title = document.createElement('strong');
                title.textContent = p.name || '';

                const info = document.createElement('div');
                info.textContent = `${p.id} · ${p.phone || ''}`;
                info.style.fontSize = '13px';
                info.style.color = '#64748b';
                info.style.marginTop = '4px';

                const dob = document.createElement('div');

                dob.textContent = 'Ngày sinh: ' + (
                    p.dob
                        ? p.dob.split('-').reverse().join('/')
                        : 'Chưa cập nhật'
                );

                dob.style.fontSize = '12px';
                dob.style.color = '#64748b';
                dob.style.marginTop = '3px';

                button.append(title, info, dob);

                button.addEventListener('click', () => {
                    selectPatient(p);
                });

                results.appendChild(button);
            });

        } catch (error) {
            if (version !== searchVersion) return;

            results.hidden = false;
            results.textContent =
                'Không tải được danh sách bệnh nhân.';
        }
    });

    form.addEventListener('reset', () => {
        searchVersion++;

        clearSelection();

        search.value = '';
        results.replaceChildren();
        results.hidden = true;
    });
}
  // ==================================================
  // 24. KHỞI TẠO GIAO DIỆN
  // ==================================================

  function init() {

    initBookingPatientSearch();
    $('topDate').textContent =
      new Date().toLocaleDateString(
        'vi-VN',
        {
          weekday: 'long',
          day: 'numeric',
          month: 'long',
          year: 'numeric'
        }
      );

    $('bookDate').min = today;
    $('bookDate').value = today;

    $('scheduleDate').value = today;

    // Chọn chuyên khoa, dịch vụ, bác sĩ

    $('bookSpecialty').addEventListener(
      'change',
      onSpecialtyChange
    );

    $('bookService').addEventListener(
      'change',
      onServiceChange
    );

    $('bookDoctor').addEventListener(
      'change',
      onBookingSlotParams
    );

    $('bookDate').addEventListener(
      'change',
      onBookingSlotParams
    );

    $('bookForm').addEventListener(
      'submit',
      submitBooking
    );

    $('bookForm').addEventListener(
      'reset',
      () => setTimeout(() => {
        $('bookDate').value = localDate();

        onSpecialtyChange();
      }, 0)
    );

    // Lọc danh sách lịch hẹn

    [
      'appointmentSearch',
      'appointmentStatus',
      'appointmentDate'
    ].forEach(id => {
      $(id).addEventListener(
        'input',
        renderAppointments
      );
    });

    $('clearAppointmentFilters')
      .addEventListener('click', () => {
        $('appointmentSearch').value = '';
        $('appointmentStatus').value = 'all';
        $('appointmentDate').value = '';

        renderAppointments();
      });

    // Tìm kiếm bệnh nhân

    $('checkinSearch').addEventListener(
      'input',
      renderCheckin
    );

    $('patientSearch').addEventListener(
      'input',
      renderPatients
    );

    // Lịch bác sĩ

    $('scheduleDate').addEventListener(
      'input',
      loadSchedule
    );

    $('queueDoctor').addEventListener(
      'change',
      renderQueue
    );

    // Tra cứu nhanh

    $('quickSearchForm').addEventListener(
      'submit',
      e => {
        e.preventDefault();

        renderQuick(
          findBooking(
            $('quickSearch').value
          )
        );
      }
    );

    // ==================================================
    // 25. XỬ LÝ NÚT THAO TÁC
    // ==================================================

    document.body.addEventListener(
      'click',
      event => {
        const btn = event.target.closest(
          '[data-go]'
        );

        if (btn) {
          go(btn.dataset.go);
          return;
        }

        const nav = event.target.closest(
          '[data-view]'
        );

        if (nav) {
          event.preventDefault();

          go(nav.dataset.view);
          return;
        }

        const act = event.target.closest(
          '[data-action]'
        );

        if (!act) return;

        if (
          act.dataset.action === 'patient'
        ) {
          $('appointmentSearch').value =
            act.dataset.patientKey || '';

          $('appointmentStatus').value = 'all';
          $('appointmentDate').value = '';

          renderAppointments();

          go('appointments');
          return;
        }

        const a = state.appointments.find(
          x => x.id === act.dataset.id
        );

        if (!a) return;

        if (
          act.dataset.action === 'detail'
        ) {
          detail(a);
          return;
        }

        if (
          ['confirm', 'checkin', 'noshow'].includes(
            act.dataset.action
          )
        ) {
          actOnAppointment(
            a,
            act.dataset.action,
            act
          );
        }
      }
    );

    // ==================================================
    // 26. THÔNG BÁO, LÀM MỚI, MENU, MODAL
    // ==================================================

    $('bellButton').addEventListener(
      'click',
      () => go('notifications')
    );

    $('refreshData').addEventListener(
      'click',
      () => {
        refresh()
          .then(
            () => toast(
              'Đã tải lại dữ liệu SQL Server.'
            )
          )
          .catch(
            e => toast(e.message)
          );
      }
    );

    (function () {
      const KEY = 'medicareSidebarCollapsed';
      const btn = $('menuToggle');

      // Khôi phục trạng thái đã lưu (dùng chung với các trang Admin)
      try {
        if (localStorage.getItem(KEY) === '1') {
          document.body.classList.add('sidebar-collapsed');
        }
      } catch (e) {}

      const sync = () => {
        const collapsed =
          document.body.classList.contains('sidebar-collapsed');
        btn.setAttribute('aria-expanded', String(!collapsed));
        btn.setAttribute('title', collapsed ? 'Mở menu' : 'Ẩn menu');
      };
      sync();

      btn.addEventListener('click', () => {
        // Điện thoại: mở menu trượt như cũ
        if (window.innerWidth < 851) {
          $('sidebar').classList.toggle('open');
          return;
        }

        // Máy tính: ẩn / hiện menu, nội dung giãn ra
        const collapsed =
          document.body.classList.toggle('sidebar-collapsed');
        try {
          localStorage.setItem(KEY, collapsed ? '1' : '0');
        } catch (e) {}
        sync();
      });
    })();

    const close = () => {
      $('detailModal').hidden = true;
    };

    $('closeModal').addEventListener(
      'click',
      close
    );

    $('modalCloseBottom').addEventListener(
      'click',
      close
    );

    $('detailModal').addEventListener(
      'click',
      e => {
        if (e.target === $('detailModal')) {
          close();
        }
      }
    );

    document.addEventListener(
      'keydown',
      e => {
        if (e.key === 'Escape') {
          close();
        }
      }
    );

    window.addEventListener(
      'hashchange',
      () => go(location.hash.slice(1))
    );

    // ==================================================
    // 27. TẢI DỮ LIỆU BAN ĐẦU
    // ==================================================

    $('appointmentRows').innerHTML =
      emptyRow(
        7,
        'Đang kết nối SQL Server...'
      );

    $('dashboardRows').innerHTML =
      emptyRow(
        6,
        'Đang kết nối SQL Server...'
      );

    refresh()
      .then(
        () => go(
          location.hash.slice(1) ||
          'dashboard'
        )
      )
      .catch(e => {
        toast(e.message);

        $('appointmentRows').innerHTML =
          emptyRow(
            7,
            'Lỗi kết nối API: ' + e.message
          );

        $('dashboardRows').innerHTML =
          emptyRow(
            6,
            'Lỗi kết nối API: ' + e.message
          );
      });
  }

  document.addEventListener(
    'DOMContentLoaded',
    init
  );

})();
