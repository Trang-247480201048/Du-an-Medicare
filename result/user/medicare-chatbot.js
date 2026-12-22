
/* MediCare AI Chatbot - FAQ + Ollama */
(() => {
  if (document.getElementById('mcb-root')) return;

  // Cùng tên miền với Flask thì tự nhận địa chỉ API.
  // Nếu website và Backend khác tên miền, cấu hình
  // window.MEDICARE_CHAT_API_BASE trong HTML.
  const API_BASE = (
    window.MEDICARE_CHAT_API_BASE || window.location.origin
  ).replace(/\/$/, '');

  const CHAT_URL = API_BASE + '/api/chatbot';

  const robot = `
    <svg xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 40 40" fill="none"
      aria-hidden="true">
      <path d="M20 5v5" stroke="currentColor"
        stroke-width="2.8" stroke-linecap="round"/>
      <path d="M17 4h6" stroke="currentColor"
        stroke-width="2.8" stroke-linecap="round"/>
      <rect x="6" y="11" width="28" height="24"
        rx="9" stroke="currentColor"
        stroke-width="3" fill="none"/>
      <path d="M3 21v6m34-6v6"
        stroke="currentColor" stroke-width="3"
        stroke-linecap="round"/>
      <circle cx="14" cy="22" r="2.3"
        fill="currentColor"/>
      <circle cx="26" cy="22" r="2.3"
        fill="currentColor"/>
      <path d="M16 28q4 3 8 0"
        stroke="currentColor"
        stroke-width="2.4"
        stroke-linecap="round"/>
    </svg>
  `;

  const sendIcon = `
    <svg xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24" fill="none"
      stroke="currentColor" stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round" aria-hidden="true">
      <path d="m22 2-7 20-4-9-9-4 20-7Z"/>
      <path d="M22 2 11 13"/>
    </svg>
  `;

  // ===============================
  // 1. TẠO GIAO DIỆN CHATBOT
  // ===============================

  const root = document.createElement('div');
  root.id = 'mcb-root';

  root.innerHTML = `
    <section
      class="mcb-window"
      id="mcb-window"
      role="dialog"
      aria-label="Trợ lý MediCare AI"
      hidden
    >
      <header class="mcb-head">
        <span class="mcb-head-avatar">${robot}</span>

        <div class="mcb-head-text">
          <strong class="mcb-head-title">
            Trợ lý MediCare AI
          </strong>
          <small class="mcb-head-sub">
            Hỗ trợ chọn chuyên khoa và hướng dẫn đặt lịch
          </small>
        </div>

        <div class="mcb-head-actions">
          <button
            type="button"
            class="mcb-icon-button"
            id="mcb-clear"
            title="Xóa cuộc trò chuyện"
            aria-label="Xóa cuộc trò chuyện"
            style="font-size:16px!important"
          >↺</button>

          <button
            type="button"
            class="mcb-icon-button"
            id="mcb-close"
            title="Đóng"
            aria-label="Đóng chatbot"
          >×</button>
        </div>
      </header>

      <div
        id="mcb-messages"
        class="mcb-messages"
        role="log"
        aria-live="polite"
        aria-relevant="additions text"
      ></div>

      <footer class="mcb-foot">
        <form class="mcb-form" id="mcb-form">
          <input
            id="mcb-input"
            class="mcb-input"
            type="text"
            maxlength="600"
            autocomplete="off"
            placeholder="Nhập câu hỏi của bạn..."
            aria-label="Nhập câu hỏi cho MediCare AI"
            required
          >

          <button
            class="mcb-send"
            id="mcb-send"
            type="submit"
            title="Gửi tin nhắn"
            aria-label="Gửi tin nhắn"
          >
            ${sendIcon}
          </button>
        </form>

        <div class="mcb-powered">
          Trợ lý AI cung cấp thông tin tham khảo,
          không thay thế bác sĩ.
        </div>
      </footer>
    </section>

    <button
      type="button"
      class="mcb-launcher"
      id="mcb-launcher"
      aria-controls="mcb-window"
      aria-expanded="false"
      aria-label="Mở trợ lý MediCare AI"
    >
      ${robot}
      <span class="mcb-online"></span>
    </button>
  `;

  document.body.appendChild(root);

  // ===============================
  // 2. LẤY CÁC THÀNH PHẦN
  // ===============================

  const win = root.querySelector('#mcb-window');
  const launcher = root.querySelector('#mcb-launcher');
  const close = root.querySelector('#mcb-close');
  const clear = root.querySelector('#mcb-clear');
  const log = root.querySelector('#mcb-messages');
  const form = root.querySelector('#mcb-form');
  const input = root.querySelector('#mcb-input');
  const send = root.querySelector('#mcb-send');

  let history = [];
  let busy = false;
  let typing = null;

    const CHAT_KEY = 'medicareChatSessionV1';
  const CHAT_TTL = 30 * 60 * 1000;

  let chatOwner = null;
  let keepHistory = false;
  let lastActivity = 0;
  let epoch = 0;

  function readSavedChat() {
    try {
      const saved = JSON.parse(
        sessionStorage.getItem(CHAT_KEY) || 'null'
      );

      if (
        !saved ||
        typeof saved.owner !== 'string' ||
        typeof saved.keep !== 'boolean' ||
        !Number.isFinite(saved.savedAt) ||
        Date.now() - saved.savedAt >= CHAT_TTL ||
        saved.savedAt > Date.now()
      ) {
        sessionStorage.removeItem(CHAT_KEY);
        return null;
      }

      return saved;
    } catch (_) {
      return null;
    }
  }

  function hasIdentifier(text) {
    return /[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:\d[\s.\-]*){9,}/
      .test(text);
  }

  function saveChat() {
    if (!chatOwner) return;

    try {
      const messages =
        keepHistory &&
        !history.some(x => hasIdentifier(x.content))
          ? history.slice(-40)
          : [];

      sessionStorage.setItem(
        CHAT_KEY,
        JSON.stringify({
          owner: chatOwner,
          keep: keepHistory,
          messages,
          savedAt: lastActivity
        })
      );
    } catch (_) {}
  }

  function clearSession() {
    epoch += 1;
    chatOwner = null;
    keepHistory = false;
    lastActivity = 0;
    history = [];

    try {
      sessionStorage.removeItem(CHAT_KEY);
    } catch (_) {}

    welcome();
  }

  window.addEventListener(
    'medicare:chat-clear',
    clearSession
  );

  async function getChatOwner() {
    const res = await fetch(
      API_BASE + '/api/auth/me',
      {
        credentials: 'include',
        cache: 'no-store'
      }
    );

    if (res.status === 401) return 'guest';

    if (!res.ok) {
      throw new Error(
        'Không xác minh được phiên đăng nhập.'
      );
    }

    const data = await res.json();

    const id =
      data.success && data.user && data.user.id;

    if (!id) {
      throw new Error(
        'Không xác minh được phiên đăng nhập.'
      );
    }

    return 'user:' + String(id);
  }

  function safeMessages(messages) {
    if (!Array.isArray(messages)) return [];

    return messages.slice(-40)
      .filter(item =>
        item &&
        ['user', 'assistant'].includes(item.role) &&
        typeof item.content === 'string' &&
        !hasIdentifier(item.content)
      )
      .map(item => ({
        role: item.role,
        content: item.content.slice(
          0,
          item.role === 'user' ? 600 : 12000
        )
      }));
  }

  async function syncChatSession() {
    const owner = await getChatOwner();

    if (
      chatOwner === owner &&
      Date.now() - lastActivity < CHAT_TTL
    ) {
      return;
    }

    const saved = readSavedChat();

    epoch += 1;
    history = [];
    keepHistory = false;
    chatOwner = owner;

    if (saved && saved.owner === owner) {
      keepHistory = saved.keep;

      history = keepHistory
        ? safeMessages(saved.messages)
        : [];

    } else if (
      saved &&
      saved.owner === 'guest' &&
      owner !== 'guest' &&
      saved.keep &&
      safeMessages(saved.messages).length &&
      window.confirm(
        'Bạn vừa đăng nhập. ' +
        'Tiếp tục hội thoại trước đó trong tab này?'
      )
    ) {
      keepHistory = true;
      history = safeMessages(saved.messages);

    } else {
      keepHistory = window.confirm(
        'Bạn có muốn giữ hội thoại tạm trong tab này ' +
        'tối đa 30 phút không hoạt động? ' +
        'Không nhập thông tin định danh hoặc ' +
        'hồ sơ sức khỏe thật. ' +
        'Chọn Hủy để trò chuyện mà không lưu qua trang.'
      );
    }

    lastActivity = Date.now();

    welcome();

    history.forEach(item => {
      addMessage(item.content, item.role);
    });

    saveChat();
  }

  window.addEventListener('pagehide', () => {
    toggle(false);
  });

  document.addEventListener(
    'visibilitychange',
    async () => {
      if (
        document.visibilityState !== 'visible' ||
        !chatOwner
      ) return;

      try {
        if (await getChatOwner() !== chatOwner) {
          clearSession();
          toggle(false);
        }
      } catch (_) {
        clearSession();
        toggle(false);
      }
    }
  );

  const scrollBottom = () => {
    log.scrollTop = log.scrollHeight;
  };

  // ===============================
  // 3. HIỂN THỊ TIN NHẮN
  // ===============================

  function addMessage(text, role, action = null, extraActions = []) {
    const item = document.createElement('div');

    item.className = 'mcb-message ' +
      (role === 'user' ? 'user' : 'assistant');

    if (role !== 'user') {
      const avatar = document.createElement('span');
      avatar.className = 'mcb-small-avatar';
      avatar.innerHTML = robot;
      item.appendChild(avatar);
    }

    const bubble = document.createElement('div');
    bubble.className = 'mcb-bubble';

    // Hiển thị văn bản an toàn, không chạy HTML
    // do AI hoặc người dùng cung cấp.
    bubble.textContent = String(text || '')
      .replace(/\*\*(.*?)\*\*/g, '$1')
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');

    // ===============================
    // 4. NÚT LIÊN KẾT TỪ FAQ
    // ===============================

const actions = [
  action,
  ...(Array.isArray(extraActions) ? extraActions : [])
];

for (const action of actions) {
  if (
    role === 'assistant' &&
    action &&
    typeof action === 'object'
  ) {
    const allowed = new Set([
      'dat-lich.html',
      'dang-ky.html',
      'dang-nhap.html',
      'trang-chu.html#chuyen-khoa',
      'trang-chu.html#quy-trinh'
    ]);

    if (
      allowed.has(action.url) &&
      typeof action.label === 'string'
    ) {
      const link = document.createElement('a');

      link.className = 'mcb-faq-action';
      link.textContent = action.label;

      const targetPage = action.url;

      link.href = new URL(
        targetPage,
        window.location.href
      ).href;

      if (targetPage === 'dat-lich.html') {
        link.addEventListener('click', async event => {
          event.preventDefault();

          try {
            const res = await fetch(
              API_BASE + '/api/auth/me',
              { credentials: 'include' }
            );

            const data = await res.json();

            window.location.href = new URL(
              res.ok && data.success
                ? 'dat-lich.html'
                : 'dang-nhap.html',
              window.location.href
            ).href;

          } catch (_) {
            window.location.href = new URL(
              'dang-nhap.html',
              window.location.href
            ).href;
          }
        });
      }

      bubble.appendChild(link);
    }
  }
}

    item.appendChild(bubble);
    log.appendChild(item);

    scrollBottom();

    return item;
  }

  // ===============================
  // 5. LỜI CHÀO VÀ CÂU HỎI NHANH
  // ===============================

  function welcome() {
    log.textContent = '';

    addMessage(
      'Xin chào! 👋 Tôi là trợ lý MediCare AI. ' +
      'Tôi có thể giúp bạn tìm hiểu chuyên khoa, ' +
      'phí khám và hướng dẫn đặt lịch.',
      'assistant'
    );

    const suggestions = document.createElement('div');
    suggestions.className = 'mcb-suggestions';

    const quickQuestions = [
      [
        'Tư vấn chuyên khoa',
        'MediCare có những chuyên khoa nào?'
      ],
      [
        'Phí khám',
        'Cho tôi biết phí khám của các chuyên khoa.'
      ],
      [
        'Hướng dẫn đặt lịch',
        'Hướng dẫn tôi đặt lịch khám trên MediCare.'
      ]
    ];

    quickQuestions.forEach(([label, msg]) => {
      const button = document.createElement('button');

      button.type = 'button';
      button.className = 'mcb-chip';
      button.textContent = label;

      button.addEventListener('click', () => {
        submit(msg);
      });

      suggestions.appendChild(button);
    });

    log.appendChild(suggestions);

    const hint = document.createElement('div');
    hint.className = 'mcb-hint';

    hint.innerHTML = `
      <span>✦</span>
      Nếu có triệu chứng khẩn cấp,
      hãy gọi 115 hoặc đến cơ sở cấp cứu.
    `;

    log.appendChild(hint);
  }

  // ===============================
  // 6. MỞ / ĐÓNG CHATBOT
  // ===============================

  function toggle(open) {
    win.hidden = !open;

    launcher.setAttribute(
      'aria-expanded',
      String(open)
    );

    launcher.setAttribute(
      'aria-label',
      open
        ? 'Đóng trợ lý MediCare AI'
        : 'Mở trợ lý MediCare AI'
    );

    if (open) {
      input.focus();
      scrollBottom();
    } else {
      launcher.focus();
    }
  }

    launcher.addEventListener('click', async () => {
    if (!win.hidden) {
      toggle(false);
      return;
    }

    if (busy) return;

    try {
      await syncChatSession();
      toggle(true);
    } catch (_) {
      clearSession();
      toggle(true);

      addMessage(
        'Chưa xác minh được phiên sử dụng. ' +
        'Vui lòng thử lại.',
        'assistant'
      );
    }
  });

  close.addEventListener('click', () => {
    toggle(false);
  });

    clear.addEventListener('click', () => {
    if (busy) return;

    epoch += 1;
    history = [];
    lastActivity = Date.now();

    saveChat();
    welcome();
    input.focus();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !win.hidden) {
      toggle(false);
    }
  });

  // ===============================
  // 7. HIỆU ỨNG ĐANG TRẢ LỜI
  // ===============================

  function loading(on) {
    busy = on;
    send.disabled = on;
    input.disabled = on;

    if (on) {
      typing = document.createElement('div');
      typing.className = 'mcb-message assistant';

      typing.innerHTML = `
        <span class="mcb-small-avatar">
          ${robot}
        </span>
        <div class="mcb-bubble mcb-typing">
          <i></i><i></i><i></i>
        </div>
      `;

      log.appendChild(typing);
      scrollBottom();
    } else if (typing) {
      typing.remove();
      typing = null;
    }
  }

  // ===============================
  // 8. GỬI CÂU HỎI ĐẾN BACKEND
  // ===============================

  async function submit(value) {
    const message = String(
      value ?? input.value
    ).trim();

    if (
      !message ||
      busy ||
      message.length > 600
    ) {
      return;
    }

        busy = true;

    try {
      await syncChatSession();
    } catch (_) {
      clearSession();
      busy = false;

      addMessage(
        'Chưa xác minh được phiên sử dụng. ' +
        'Vui lòng thử lại.',
        'assistant'
      );

      return;
    }

    const requestOwner = chatOwner;
    const requestEpoch = epoch;

    input.value = '';

    addMessage(message, 'user');
    loading(true);

    try {
      const controller = new AbortController();

      // Thời gian chờ AI tối đa 150 giây.
    const timeout = setTimeout(() => {
      controller.abort();
    }, 150000);

      let response;

      try {
        response = await fetch(CHAT_URL, {
        method: 'POST',
        credentials: 'include',

          headers: {
            'Content-Type': 'application/json'
          },

          body: JSON.stringify({
            message,
            history: history.slice(-40)
          }),

          signal: controller.signal
        });
      } finally {
        clearTimeout(timeout);
      }

      const data = await response.json();

      if (
        !response.ok ||
        !data.success ||
        !data.reply
      ) {
        throw new Error(
          data.message ||
          'Không thể kết nối trợ lý AI.'
        );
      }

            // Kiểm tra lại tài khoản trước khi lưu.
      if (
        requestEpoch !== epoch ||
        await getChatOwner() !== requestOwner
      ) {
        loading(false);
        clearSession();
        toggle(false);
        return;
      }

      // Không lưu lượt chứa thông tin định danh.
      if (
        data.source !== 'privacy' &&
        !hasIdentifier(message) &&
        !hasIdentifier(data.reply)
      ) {
        history.push(
          {
            role: 'user',
            content: message
          },
          {
            role: 'assistant',
            content: data.reply
          }
        );

        history = history.slice(-40);
      }

      lastActivity = Date.now();
      saveChat();

      loading(false);

      // Nếu Backend tìm thấy FAQ,
      // data.action chứa nút điều hướng.
      addMessage(
        data.reply,
        'assistant',
        data.action,
        data.actions
      );

    } catch (err) {
      loading(false);

      if (requestEpoch !== epoch) return;

      let errorMessage;

      if (err.name === 'AbortError') {
        errorMessage =
          'AI phản hồi quá lâu. Bạn thử lại nhé.';
      } else if (err instanceof TypeError) {
        errorMessage =
          'Không kết nối được Backend. ' +
          'Hãy kiểm tra API và cấu hình CORS.';
      } else {
        errorMessage =
          err.message ||
          'Có lỗi xảy ra, bạn thử lại nhé.';
      }

      addMessage(errorMessage, 'assistant');

    } finally {
      input.disabled = false;
      input.focus();
    }
  }

  // ===============================
  // 9. XỬ LÝ FORM GỬI TIN NHẮN
  // ===============================

  form.addEventListener('submit', event => {
    event.preventDefault();
    submit();
  });

  // Khởi tạo lời chào
  welcome();
})();
