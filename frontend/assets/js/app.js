(function () {
    "use strict";

    const config = window.GESDOC_CONFIG;
    const appUrl = new URL(config.appUrl, window.location.href);
    if (
        window.location.hostname === "auth.shalombiladi.com" &&
        appUrl.hostname === "gestion.shalombiladi.com"
    ) {
        window.location.replace(appUrl.origin + "/");
        return;
    }
    const apiBase = config.apiBase;
    const content = document.getElementById("app-content");
    const sectionTitle = document.getElementById("page-section-title");
    const pageTitle = document.getElementById("page-title");
    const pageDescription = document.getElementById("page-description");
    const pageStatus = document.getElementById("page-status");
    const collaboratorTheme = document.getElementById("collaborator-theme");
    const nav = document.getElementById("main-nav");
    const sidebar = document.getElementById("sidebar");
    const menuToggle = document.getElementById("menu-toggle");
    const sidebarBackdrop = document.getElementById("sidebar-backdrop");
    const topbarActions = document.getElementById("topbar-actions");
    const notificationToggle = document.getElementById("notification-toggle");
    const notificationPanel = document.getElementById("notification-panel");
    const notificationCount = document.getElementById("notification-count");
    const notificationList = document.getElementById("notification-list");
    const notificationReadAll = document.getElementById("notification-read-all");
    const roleLabels = { ADMIN: "Administrador", RRHH: "Recursos Humanos", COLABORADOR: "Colaborador" };
    const COMMERCIAL_PAGE_SIZE = 50;
    const EMPLOYEE_PAGE_SIZE = 8;
    const CONTRACT_TYPES = {
        fixed: {
            es: "Término fijo", en: "Fixed-term", pt: "Prazo determinado", fr: "CDD"
        },
        project: {
            es: "Obra / Labor", en: "Project-based", pt: "Por obra", fr: "Contrat de chantier"
        },
        indefinite: {
            es: "Término indefinido", en: "Indefinite-term", pt: "Prazo indeterminado", fr: "CDI"
        },
        services: {
            es: "Prestación de servicios", en: "Service contract",
            pt: "Prestação de serviços", fr: "Prestation de services"
        },
        apprenticeship: {
            es: "Aprendizaje", en: "Apprenticeship", pt: "Aprendizagem", fr: "Apprentissage"
        }
    };
    const commercialOffsets = {
        jobs: 0, projects: 0, quotes: 0, applications: 0, audit: 0
    };
    const commercialFilters = { jobs: {}, projects: {}, audit: {} };
    let companyMenuOpen = true;
    let currentUser;
    let csrfToken = "";
    let notificationItems = [];
    let notificationUnreadCount = 0;
    let notificationError = "";
    let notificationRefreshInProgress = false;
    let fileViewerDialog;
    let fileViewerObjectUrl = "";
    let fileViewerFile = null;

    class GesdocAccessDeniedError extends Error {}

    function setSidebarOpen(isOpen) {
        sidebar.classList.toggle("open", isOpen);
        menuToggle.setAttribute("aria-expanded", String(isOpen));
        menuToggle.setAttribute("aria-label", isOpen ? "Cerrar menú" : "Abrir menú");
        sidebarBackdrop.hidden = !isOpen;
    }

    function escapeHtml(value) {
        return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
            return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
        });
    }

    function normalizeRole(value) {
        const role = String(value || "").trim().toUpperCase().replace(/[\s-]+/g, "_");
        const aliases = {
            ADMIN: "ADMIN",
            ADMINISTRADOR: "ADMIN",
            ADMINISTRATOR: "ADMIN",
            RRHH: "RRHH",
            RECURSOS: "RRHH",
            RECURSOS_HUMANOS: "RRHH",
            GERENTE: "RRHH",
            MANAGER: "RRHH",
            COLABORADOR: "COLABORADOR",
            EMPLOYEE: "COLABORADOR"
        };
        return aliases[role] || role;
    }

    function toast(message, isError) {
        const node = document.createElement("div");
        node.className = "toast" + (isError ? " error" : "");
        node.textContent = message;
        document.getElementById("toast-region").appendChild(node);
        window.setTimeout(function () { node.remove(); }, 4200);
    }

    function ensureFileViewer() {
        if (fileViewerDialog) return fileViewerDialog;

        fileViewerDialog = document.createElement("dialog");
        fileViewerDialog.className = "file-viewer-dialog";
        fileViewerDialog.setAttribute("aria-label", "Visualizador de archivos");
        fileViewerDialog.innerHTML =
            '<div class="file-viewer-header"><div><p class="eyebrow">VISUALIZADOR DE ARCHIVOS</p>' +
            '<h2 class="file-viewer-title"></h2></div><div class="file-viewer-actions">' +
            '<button class="button secondary file-viewer-download" type="button">Descargar</button>' +
            '<button class="button secondary file-viewer-close" type="button" aria-label="Cerrar visualizador">Cerrar</button>' +
            '</div></div><div class="file-viewer-body"></div>';
        fileViewerDialog.querySelector(".file-viewer-close").addEventListener("click", function () {
            fileViewerDialog.close();
        });
        fileViewerDialog.querySelector(".file-viewer-download").addEventListener("click", function () {
            if (fileViewerFile) downloadBlob(fileViewerFile.blob, fileViewerFile.filename);
        });
        fileViewerDialog.addEventListener("click", function (event) {
            if (event.target === fileViewerDialog) fileViewerDialog.close();
        });
        fileViewerDialog.addEventListener("close", clearFileViewer);
        document.body.appendChild(fileViewerDialog);
        return fileViewerDialog;
    }

    function clearFileViewer() {
        if (fileViewerObjectUrl) URL.revokeObjectURL(fileViewerObjectUrl);
        fileViewerObjectUrl = "";
        fileViewerFile = null;
        if (fileViewerDialog) fileViewerDialog.querySelector(".file-viewer-body").replaceChildren();
    }

    function downloadBlob(blob, filename) {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename || "documento";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    }

    async function fetchPrivateFile(path) {
        const response = await fetch(apiBase + path, {
            credentials: "include"
        });
        if (response.status === 401) {
            window.location.assign(config.loginUrl);
            throw new Error("Sesión expirada.");
        }
        if (!response.ok) {
            let detail = "No fue posible obtener el archivo.";
            try {
                const payload = await response.json();
                detail = payload.detail || detail;
            } catch (_) {
                detail = response.statusText || detail;
            }
            throw new Error(detail);
        }

        const contentDisposition = response.headers.get("Content-Disposition") || "";
        const suggestedName = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(contentDisposition);
        let filename = suggestedName && (suggestedName[1] || suggestedName[2]);
        if (filename) {
            try { filename = decodeURIComponent(filename); } catch (_) {}
        }
        return {
            blob: await response.blob(),
            filename: filename || "documento",
            contentType: response.headers.get("Content-Type") || ""
        };
    }

    async function api(path, options) {
        const settings = options || {};
        const headers = new Headers(settings.headers || {});
        if (settings.body && !(settings.body instanceof FormData)) headers.set("Content-Type", "application/json");
        if (settings.method && !["GET", "HEAD", "OPTIONS"].includes(settings.method.toUpperCase())) {
            if (csrfToken) headers.set("X-CSRFToken", csrfToken);
        }
        const response = await fetch(apiBase + path, Object.assign({}, settings, {
            headers: headers,
            credentials: "include"
        }));
        if (response.status === 401) {
            window.location.assign(config.loginUrl);
            throw new Error("Sesión expirada.");
        }
        if (response.status === 403 && path === "/me/") {
            throw new GesdocAccessDeniedError("El usuario no está habilitado en GesDoc.");
        }
        if (!response.ok) {
            let detail = "No fue posible completar la solicitud.";
            try {
                const payload = await response.json();
                detail = payload.detail || JSON.stringify(payload);
            } catch (_) {
                detail = response.statusText || detail;
            }
            throw new Error(detail);
        }
        if (response.status === 204) return null;
        return response.json();
    }

    function safeNotificationUrl(value) {
        return typeof value === "string" && /^#[a-zA-Z0-9/_-]+$/.test(value) ?
            value : "#inicio";
    }

    function formatNotificationDate(value) {
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? "" : date.toLocaleString("es-CO", {
            dateStyle: "medium",
            timeStyle: "short"
        });
    }

    function renderNotifications() {
        notificationCount.hidden = notificationUnreadCount < 1;
        notificationCount.textContent = notificationUnreadCount > 9 ?
            "9+" : String(notificationUnreadCount);
        notificationToggle.setAttribute(
            "aria-label",
            notificationUnreadCount ?
                "Notificaciones, " + notificationUnreadCount + " sin leer" : "Notificaciones"
        );
        if (notificationError) {
            notificationList.innerHTML = '<p class="notification-empty">' +
                escapeHtml(notificationError) + "</p>";
            return;
        }
        if (!notificationItems.length) {
            notificationList.innerHTML = '<p class="notification-empty">No tienes notificaciones por ahora.</p>';
            return;
        }
        notificationList.innerHTML = notificationItems.map(function (item) {
            const unread = !item.leida_en;
            return '<button class="notification-item' + (unread ? " unread" : "") +
                '" type="button" data-notification-id="' + escapeHtml(item.id) +
                '" data-notification-url="' + escapeHtml(safeNotificationUrl(item.url)) + '">' +
                '<span class="notification-item-title">' + escapeHtml(item.titulo) + "</span>" +
                '<span class="notification-item-message">' + escapeHtml(item.mensaje) + "</span>" +
                '<span class="notification-item-date">' + escapeHtml(formatNotificationDate(item.creado_en)) +
                "</span></button>";
        }).join("");
    }

    async function refreshNotifications(showError) {
        if (notificationRefreshInProgress) return;
        notificationRefreshInProgress = true;
        try {
            const data = await api("/notificaciones/");
            notificationItems = Array.isArray(data.results) ? data.results : [];
            notificationUnreadCount = Number(data.unread_count) || 0;
            notificationError = "";
        } catch (error) {
            notificationError = error.message || "No fue posible cargar las notificaciones.";
            if (!showError && notificationPanel.hidden) return;
        } finally {
            notificationRefreshInProgress = false;
        }
        renderNotifications();
    }

    async function downloadPrivateFile(path, filename) {
        const file = await fetchPrivateFile(path);
        downloadBlob(file.blob, filename || file.filename);
    }

    async function previewPrivateFile(path, title, filename) {
        const file = await fetchPrivateFile(path);
        if (filename) file.filename = filename;

        const dialog = ensureFileViewer();
        clearFileViewer();
        fileViewerFile = file;
        dialog.querySelector(".file-viewer-title").textContent = title || file.filename;
        const body = dialog.querySelector(".file-viewer-body");
        const extension = file.filename.toLowerCase().split(".").pop();
        const previewTypes = {
            pdf: "application/pdf",
            jpg: "image/jpeg",
            jpeg: "image/jpeg",
            png: "image/png"
        };
        const previewType = previewTypes[extension];

        if (previewType) {
            fileViewerObjectUrl = URL.createObjectURL(
                new Blob([file.blob], { type: previewType })
            );
            if (extension === "pdf") {
                const frame = document.createElement("iframe");
                frame.className = "file-viewer-pdf";
                frame.src = fileViewerObjectUrl;
                frame.title = title || file.filename;
                body.appendChild(frame);
            } else {
                const image = document.createElement("img");
                image.className = "file-viewer-image";
                image.src = fileViewerObjectUrl;
                image.alt = title || file.filename;
                body.appendChild(image);
            }
        } else {
            const message = document.createElement("p");
            message.className = "file-viewer-unsupported";
            message.textContent =
                "Este formato no se puede previsualizar aquí. Usa Descargar para abrirlo en tu dispositivo.";
            body.appendChild(message);
        }

        if (!dialog.open) dialog.showModal();
        dialog.querySelector(".file-viewer-close").focus();
    }

    content.addEventListener("click", async function (event) {
        if (!(event.target instanceof Element)) return;
        const button = event.target.closest(".private-file-preview, .private-file-download");
        if (!button || !content.contains(button)) return;
        button.disabled = true;
        try {
            if (button.classList.contains("private-file-preview")) {
                await previewPrivateFile(
                    button.dataset.path,
                    button.dataset.title,
                    button.dataset.filename
                );
            } else {
                await downloadPrivateFile(button.dataset.path, button.dataset.filename || "");
            }
        } catch (error) {
            toast(error.message, true);
        } finally {
            button.disabled = false;
        }
    });

    function userSummary() {
        const summary = document.getElementById("user-summary");
        summary.hidden = false;
        summary.innerHTML = "<strong>" + escapeHtml(currentUser.nombre) + "</strong><span>" +
            escapeHtml(roleLabels[currentUser.rol] || currentUser.rol) + "</span>";
    }

    function navItems() {
        if (currentUser.rol === "ADMIN") return [
            ["inicio", "Dashboard / Semáforo"], ["personas", "Personas y dotación"],
            ["documentos", "Archivo corporativo"], ["cuentas", "Cuentas / correos"],
            ["actividad", "Actividad"]
        ];
        if (currentUser.rol === "RRHH") return [
            ["inicio", "Panel de gestión"], ["personas", "Personas y dotación"],
            ["documentos", "Archivo corporativo"]
        ];
        if (currentUser.rol === "COLABORADOR") return [
            ["inicio", "Mi portal"], ["documentos", "Mis documentos"], ["dotacion", "Mi dotación"]
        ];
        return [];
    }

    function companyWebsiteItems() {
        if (currentUser.rol === "ADMIN" || currentUser.rol === "RRHH") return [
            ["cotizaciones", "Cotizaciones"], ["ofertas", "Ofertas laborales"], ["proyectos", "Portafolio"],
            ["postulaciones", "Postulaciones"], ["auditoria", "Auditoría del sitio"]
        ];
        return [];
    }

    function setNavigation(active) {
        const items = navItems();
        const websiteItems = companyWebsiteItems();
        const websiteActive = websiteItems.some(function (item) { return active === item[0]; });
        nav.innerHTML = items.map(function (item) {
            return '<a class="nav-link ' + (active === item[0] ? "active" : "") +
                '" href="#' + item[0] + '">' + escapeHtml(item[1]) + "</a>";
        }).join("") + (websiteItems.length ? '<details class="nav-group"' +
            (websiteActive || companyMenuOpen ? " open" : "") + '><summary>Sitio web Shalom</summary><div class="nav-submenu">' +
            websiteItems.map(function (item) {
                return '<a class="nav-link ' + (active === item[0] ? "active" : "") +
                    '" href="#' + item[0] + '">' + escapeHtml(item[1]) + "</a>";
            }).join("") + "</div></details>" : "");
        const websiteMenu = nav.querySelector(".nav-group");
        if (websiteMenu) {
            websiteMenu.addEventListener("toggle", function () {
                companyMenuOpen = websiteMenu.open;
            });
        }
        nav.querySelectorAll(".nav-link").forEach(function (link) {
            link.addEventListener("click", function () { setSidebarOpen(false); });
        });
    }

    function pageHeading(heading, description) {
        sectionTitle.textContent = heading;
        pageDescription.textContent = description;
        pageDescription.hidden = false;
        return "";
    }

    async function renderAccountManagement() {
        const [users, employees] = await Promise.all([
            api("/usuarios/"), api("/empleados/")
        ]);
        const employeeOptions = '<option value="">Sin ficha asociada</option>' + employees.map(function (employee) {
            return '<option value="' + escapeHtml(employee.id) + '">' +
                escapeHtml(employee.nombres + " " + employee.apellidos + " · " + employee.numero_documento) +
                "</option>";
        }).join("");
        const roleOptions = [
            ["ADMIN", "Administrador"], ["RRHH", "Recursos Humanos"], ["COLABORADOR", "Colaborador"]
        ];
        const rows = users.map(function (user) {
            const name = [user.first_name, user.last_name].filter(Boolean).join(" ") || user.username;
            const roles = roleOptions.map(function (role) {
                return '<option value="' + role[0] + '"' + (normalizeRole(user.rol) === role[0] ? " selected" : "") +
                    ">" + role[1] + "</option>";
            }).join("");
            return '<tr data-active="' + String(user.is_active) + '" data-search="' +
                escapeHtml([name, user.email, user.username].join(" ").toLowerCase()) + '">' +
                "<td>" + escapeHtml(name) + "</td>" +
                '<td><input class="search-input account-email" type="email" value="' + escapeHtml(user.email) +
                '" aria-label="Correo de ' + escapeHtml(user.username) + '" required></td>' +
                "<td>" + escapeHtml(user.username) + "</td>" +
                '<td><select class="account-role" aria-label="Rol de ' + escapeHtml(user.username) + '">' + roles + "</select></td>" +
                '<td><select class="account-employee" aria-label="Ficha de empleado de ' + escapeHtml(user.username) + '">' +
                employeeOptions.replace(
                    '<option value="' + escapeHtml(user.empleado || "") + '">',
                    '<option value="' + escapeHtml(user.empleado || "") + '" selected>'
                ) + "</select></td>" +
                '<td><span class="badge ' + (user.is_active ? "green" : "red") + '">' +
                (user.is_active ? "Activa" : "Desactivada") + "</span></td>" +
                '<td class="account-actions"><button class="button secondary account-save" data-id="' +
                escapeHtml(user.id) + '">Guardar</button><button class="button secondary account-toggle" data-id="' +
                escapeHtml(user.id) + '" data-active="' + String(user.is_active) + '">' +
                (user.is_active ? "Desactivar" : "Activar") + '</button><button class="button secondary account-delete" data-id="' +
                escapeHtml(user.id) + '">Eliminar</button></td></tr>';
        }).join("");

        content.innerHTML = pageHeading("Cuentas / correos", "Administra las cuentas GesDoc, su acceso, rol y ficha de empleado.") +
            '<section class="grid"><article class="card span-12"><div class="account-heading"><div><h3>Cuentas registradas</h3>' +
            '<p class="muted">Solo los usuarios activos pueden ingresar. Las cuentas autentican mediante SSO.</p></div>' +
            '<div class="account-filters"><input class="search-input" id="account-search" type="search" placeholder="Buscar correo o usuario" aria-label="Buscar cuentas">' +
            '<select class="search-input" id="account-status-filter" aria-label="Filtrar cuentas">' +
            '<option value="active">Activas</option><option value="all">Todas</option><option value="inactive">Desactivadas</option></select></div></div>' +
            (users.length ? '<div class="table-wrap"><table class="accounts-table"><thead><tr>' +
                "<th>Nombre</th><th>Correo</th><th>Usuario</th><th>Rol</th><th>Empleado vinculado</th><th>Estado</th><th>Acciones</th>" +
                "</tr></thead><tbody>" + rows + "</tbody></table></div>" :
                '<p class="empty">No hay cuentas GesDoc registradas.</p>') + '</article>' +
            '<article class="card span-12"><h3>Agregar cuenta</h3><p class="muted">Ingresa el identificador estable <code>sub</code> que entrega Auth. El correo por sí solo no identifica una cuenta SSO.</p>' +
            '<form id="account-create-form"><div class="form-grid">' +
            '<div class="field"><label for="account-first-name">Nombres</label><input id="account-first-name" name="first_name" maxlength="150"></div>' +
            '<div class="field"><label for="account-last-name">Apellidos</label><input id="account-last-name" name="last_name" maxlength="150"></div>' +
            '<div class="field"><label for="account-username">Usuario</label><input id="account-username" name="username" required maxlength="150"></div>' +
            '<div class="field"><label for="account-email">Correo</label><input id="account-email" name="email" type="email" required></div>' +
            '<div class="field"><label for="account-sub">Identificador SSO (sub)</label><input id="account-sub" name="external_id" required maxlength="160"></div>' +
            '<div class="field"><label for="account-role">Rol</label><select id="account-role" name="rol" required>' +
            roleOptions.map(function (role) {
                return '<option value="' + role[0] + '"' + (role[0] === "COLABORADOR" ? " selected" : "") + ">" + role[1] + "</option>";
            }).join("") + '</select></div><div class="field" id="account-employee-field"><label for="account-employee">Ficha de empleado</label>' +
            '<select id="account-employee" name="empleado">' + employeeOptions + '</select><small class="muted">Obligatoria para el rol Colaborador.</small></div></div>' +
            '<div class="form-actions"><button class="button" type="submit">Crear cuenta</button></div></form></article></section>';

        const createForm = document.getElementById("account-create-form");
        const roleSelect = document.getElementById("account-role");
        const employeeSelect = document.getElementById("account-employee");
        function updateEmployeeRequirement() {
            employeeSelect.required = roleSelect.value === "COLABORADOR";
        }
        roleSelect.addEventListener("change", updateEmployeeRequirement);
        updateEmployeeRequirement();

        createForm.addEventListener("submit", async function (event) {
            event.preventDefault();
            const submit = createForm.querySelector('button[type="submit"]');
            const payload = Object.fromEntries(new FormData(createForm).entries());
            payload.empleado = payload.empleado || null;
            submit.disabled = true;
            try {
                await api("/usuarios/", { method: "POST", body: JSON.stringify(payload) });
                toast("Cuenta creada. El usuario ya puede ingresar con SSO.");
                await renderAccountManagement();
            } catch (error) {
                toast(error.message, true);
            } finally {
                submit.disabled = false;
            }
        });

        document.querySelectorAll(".account-save").forEach(function (button) {
            button.addEventListener("click", async function () {
                const row = button.closest("tr");
                button.disabled = true;
                try {
                    await api("/usuarios/" + button.dataset.id + "/", {
                        method: "PATCH",
                        body: JSON.stringify({
                            email: row.querySelector(".account-email").value,
                            rol: row.querySelector(".account-role").value,
                            empleado: row.querySelector(".account-employee").value || null
                        })
                    });
                    toast("Cuenta actualizada.");
                    await renderAccountManagement();
                } catch (error) {
                    toast(error.message, true);
                    button.disabled = false;
                }
            });
        });

        document.querySelectorAll(".account-toggle").forEach(function (button) {
            button.addEventListener("click", async function () {
                button.disabled = true;
                try {
                    await api("/usuarios/" + button.dataset.id + "/", {
                        method: "PATCH",
                        body: JSON.stringify({ is_active: button.dataset.active !== "true" })
                    });
                    toast(button.dataset.active === "true" ? "Cuenta desactivada." : "Cuenta activada.");
                    await renderAccountManagement();
                } catch (error) {
                    toast(error.message, true);
                    button.disabled = false;
                }
            });
        });

        document.querySelectorAll(".account-delete").forEach(function (button) {
            button.addEventListener("click", async function () {
                const row = button.closest("tr");
                const email = row.querySelector(".account-email").value;
                if (!window.confirm("¿Eliminar definitivamente la cuenta " + email + "?")) return;
                button.disabled = true;
                try {
                    await api("/usuarios/" + button.dataset.id + "/", { method: "DELETE" });
                    toast("Cuenta eliminada.");
                    await renderAccountManagement();
                } catch (error) {
                    toast(error.message, true);
                    button.disabled = false;
                }
            });
        });

        const search = document.getElementById("account-search");
        const statusFilter = document.getElementById("account-status-filter");
        function filterAccounts() {
            const query = search.value.trim().toLowerCase();
            document.querySelectorAll(".accounts-table tbody tr").forEach(function (row) {
                const matchesQuery = row.dataset.search.includes(query);
                const matchesStatus = statusFilter.value === "all" ||
                    row.dataset.active === String(statusFilter.value === "active");
                row.hidden = !matchesQuery || !matchesStatus;
            });
        }
        search.addEventListener("input", filterAccounts);
        statusFilter.addEventListener("change", filterAccounts);
    }

    function table(headers, rows, emptyMessage) {
        if (!rows.length) return '<div class="empty">' + escapeHtml(emptyMessage) + "</div>";
        return '<div class="table-wrap"><table><thead><tr>' +
            headers.map(function (cell) { return "<th>" + escapeHtml(cell) + "</th>"; }).join("") +
            "</tr></thead><tbody>" + rows.map(function (row) {
                return "<tr>" + row.map(function (cell) { return "<td>" + cell + "</td>"; }).join("") + "</tr>";
            }).join("") + "</tbody></table></div>";
    }

    function installCreateForm(id, endpoint, completionMessage) {
            const form = document.getElementById(id);
            if (!form) return;
            form.addEventListener("submit", async function (event) {
                event.preventDefault();
                const button = form.querySelector('button[type="submit"]');
                button.disabled = true;
                try {
                    await api(endpoint, { method: "POST", body: new FormData(form) });
                    toast(completionMessage);
                    await renderRoute();
                } catch (error) {
                    toast(error.message, true);
                    button.disabled = false;
                }
            });
    }

    async function renderDashboard() {
        const data = await api("/dashboard/");
        const alerts = data.alertas || [];
        content.innerHTML = pageHeading(currentUser.rol === "ADMIN" ? "Dashboard administrativo" : "Gestión de personas", "Alertas de vencimiento, personal y búsqueda global.") +
            '<section class="grid">' +
            '<article class="card span-4"><div class="metric">' + escapeHtml(data.total_empleados) +
            '</div><div class="metric-label">Empleados registrados</div></article>' +
            '<article class="card span-8"><h3>Buscador global</h3><form id="search-form" class="search-row">' +
            '<input class="search-input" name="q" placeholder="Nombre o número de documento" aria-label="Buscar empleado">' +
            '<button class="button" type="submit">Buscar</button></form><div id="search-results"></div></article>' +
            '<article class="card span-12"><h3>Semáforo de vencimientos · 30 / 15 / 7 días</h3>' +
            (alerts.length ? '<div class="alert-list">' + alerts.map(function (alert) {
                return '<div class="alert-item ' + (alert.dias_restantes <= 7 ? "urgent" : "") + '"><div><strong>' +
                    escapeHtml(alert.tipo + ": " + alert.titulo) + '</strong><p>' +
                    escapeHtml(alert.empleado || "Documento corporativo") +
                    " · vence " + escapeHtml(alert.fecha) + '</p></div><span class="badge ' +
                    (alert.dias_restantes <= 7 ? "red" : "orange") + '">' +
                    escapeHtml(alert.dias_restantes + " días") + "</span></div>";
            }).join("") + "</div>" : '<div class="empty">No hay vencimientos en los próximos 30 días.</div>') +
            "</article></section>";
        document.getElementById("search-form").addEventListener("submit", async function (event) {
            event.preventDefault();
            const query = new FormData(event.currentTarget).get("q");
            try {
                const results = await api("/dashboard/?q=" + encodeURIComponent(query));
                document.getElementById("search-results").innerHTML = table(
                    ["Empleado", "Documento", "Cargo", "Empresa"],
                    results.busqueda.map(function (person) {
                        return [escapeHtml(person.nombre), escapeHtml(person.documento), escapeHtml(person.cargo), escapeHtml(person.empresa)];
                    }), "No se encontraron empleados."
                );
            } catch (error) { toast(error.message, true); }
        });
    }

    async function renderEmployeeWorkspace() {
        const [companies, employees] = await Promise.all([
            api("/empresas/"), api("/empleados/")
        ]);
        const activeCompanies = companies.filter(function (company) { return company.activa; });
        const companyOptions = activeCompanies.map(function (company) {
            return '<option value="' + escapeHtml(company.id) + '">' + escapeHtml(company.nombre) + "</option>";
        }).join("");
        content.innerHTML = pageHeading("Personas y dotación", "Busca, filtra y abre el expediente individual de cada empleado.") +
            '<section class="grid"><article class="card span-12"><div class="people-toolbar"><div><h3>Empleados</h3>' +
            '<p class="muted">' + employees.length + ' personas registradas</p></div><button class="button" id="toggle-new-employee" type="button"' +
            (activeCompanies.length ? "" : ' disabled title="Primero agrega una obra o empresa activa"') + '>Nuevo empleado</button></div>' +
            (activeCompanies.length ? "" : '<p class="empty people-company-hint">Para registrar personas, primero agrega una obra o empresa activa.</p>') +
            '<div class="people-filters"><input class="search-input" id="people-search" type="search" placeholder="Nombre o documento" aria-label="Buscar empleados">' +
            '<select class="search-input" id="people-company-filter" aria-label="Filtrar por obra">' +
            '<option value="">Todas las obras</option>' + companies.map(function (company) {
                return '<option value="' + escapeHtml(company.nombre) + '">' + escapeHtml(company.nombre) + "</option>";
            }).join("") + '</select><select class="search-input" id="people-job-filter" aria-label="Filtrar por cargo"><option value="">Todos los cargos</option>' +
            Array.from(new Set(employees.map(function (person) { return person.cargo; }).filter(Boolean))).sort().map(function (job) {
                return '<option value="' + escapeHtml(job) + '">' + escapeHtml(job) + "</option>";
            }).join("") + '</select><select class="search-input" id="people-role-filter" aria-label="Filtrar por rol"><option value="">Todos los roles</option>' +
            [["ADMIN", "Administrador"], ["RRHH", "Recursos Humanos"], ["COLABORADOR", "Colaborador"], ["SIN_CUENTA", "Sin cuenta"]].map(function (item) {
                return '<option value="' + item[0] + '">' + item[1] + "</option>";
            }).join("") + '</select><label class="people-group-label">Agrupar por<select class="search-input" id="people-group">' +
            '<option value="none">Sin agrupar</option><option value="obra">Obra asignada</option><option value="cargo">Cargo</option><option value="rol">Rol GesDoc</option>' +
            '</select></label><div class="people-view-toggle" role="group" aria-label="Tipo de vista">' +
            '<button type="button" class="button secondary active" data-view="cards">Tarjetas</button><button type="button" class="button secondary" data-view="list">Lista</button></div></div>' +
            '<div id="people-results"></div></article>' +
            '<article class="card span-12 people-create" id="people-create" hidden><div class="people-toolbar"><div><h3>Registrar empleado</h3>' +
            '<p class="muted">Crea la ficha laboral. La cuenta de acceso SSO se puede vincular después desde Cuentas / correos.</p></div>' +
            '<button class="button secondary" id="cancel-new-employee" type="button">Cerrar</button></div>' +
            '<form id="employee-form"><div class="form-grid"><div class="field"><label for="employee-company">Obra / empresa</label>' +
            '<select id="employee-company" name="empresa_asignada" required>' + companyOptions + '</select></div>' +
            '<div class="field"><label for="employee-id-type">Tipo de documento</label><input id="employee-id-type" name="tipo_documento" required maxlength="20"></div>' +
            '<div class="field"><label for="employee-id-number">Número de documento</label><input id="employee-id-number" name="numero_documento" required maxlength="40"></div>' +
            '<div class="field"><label for="employee-first-name">Nombres</label><input id="employee-first-name" name="nombres" required maxlength="120"></div>' +
            '<div class="field"><label for="employee-last-name">Apellidos</label><input id="employee-last-name" name="apellidos" required maxlength="120"></div>' +
            '<div class="field"><label for="employee-job">Cargo</label><input id="employee-job" name="cargo" maxlength="120"></div>' +
            '<div class="field"><label for="employee-phone">Teléfono</label><input id="employee-phone" name="telefono" maxlength="40"></div>' +
            '<div class="field"><label for="employee-shirt-size">Talla de camisa</label><input id="employee-shirt-size" name="talla_camisa" maxlength="20"></div>' +
            '<div class="field"><label for="employee-pants-size">Talla de pantalón</label><input id="employee-pants-size" name="talla_pantalon" maxlength="20"></div>' +
            '<div class="field"><label for="employee-emergency-name">Contacto de emergencia</label><input id="employee-emergency-name" name="contacto_emergencia_nombre" maxlength="160"></div>' +
            '<div class="field"><label for="employee-emergency-phone">Teléfono de emergencia</label><input id="employee-emergency-phone" name="contacto_emergencia_telefono" maxlength="40"></div></div>' +
            '<div class="form-actions"><button class="button" type="submit">Guardar empleado</button></div></form></article>' +
            '<article class="card span-12"><details class="company-create"><summary>Agregar obra o empresa</summary><form id="company-form"><div class="form-grid">' +
            '<div class="field"><label>Nombre</label><input name="nombre" required maxlength="180"></div><div class="field"><label>NIT</label><input name="nit" required maxlength="30"></div>' +
            '<div class="field"><label>Tipo</label><input name="tipo" required maxlength="80"></div><div class="field"><label>Dirección de obra principal</label><input name="direccion_obra_principal" maxlength="255"></div></div>' +
            '<div class="form-actions"><button class="button" type="submit">Guardar obra / empresa</button></div></form></details></article></section>';

        const results = document.getElementById("people-results");
        const filters = {
            search: document.getElementById("people-search"),
            company: document.getElementById("people-company-filter"),
            job: document.getElementById("people-job-filter"),
            role: document.getElementById("people-role-filter"),
            group: document.getElementById("people-group")
        };
        let view = "cards";
        let currentPage = 0;
        function employeeCard(person) {
            const name = [person.nombres, person.apellidos].filter(Boolean).join(" ");
            const role = roleLabels[normalizeRole(person.rol_gesdoc)] || (person.rol_gesdoc ? person.rol_gesdoc : "Sin cuenta GesDoc");
            return '<a class="employee-card" href="#persona/' + encodeURIComponent(person.id) + '/resumen">' +
                '<span class="avatar">' + escapeHtml((person.nombres || "E")[0] + ((person.apellidos || "")[0] || "")) + '</span>' +
                '<span class="employee-card-main"><strong>' + escapeHtml(name) + '</strong><span>' +
                escapeHtml(person.cargo || "Cargo sin registrar") + '</span><small>' + escapeHtml(person.empresa_nombre || "Sin obra asignada") +
                '</small></span><span class="employee-card-meta"><span class="badge">' + escapeHtml(person.estado) +
                '</span><span class="badge orange">' + escapeHtml(role) + '</span><small>Documento · ' +
                escapeHtml(person.numero_documento) + "</small></span></a>";
        }
        function renderList() {
            const query = filters.search.value.trim().toLowerCase();
            const filtered = employees.filter(function (person) {
                const role = normalizeRole(person.rol_gesdoc || "");
                return (!query || [person.nombres, person.apellidos, person.numero_documento, person.cargo, person.empresa_nombre]
                    .join(" ").toLowerCase().includes(query)) &&
                    (!filters.company.value || person.empresa_nombre === filters.company.value) &&
                    (!filters.job.value || person.cargo === filters.job.value) &&
                    (filters.role.value === "" ? true : filters.role.value === "SIN_CUENTA" ?
                        !person.rol_gesdoc : role === filters.role.value);
            });
            if (!filtered.length) {
                currentPage = 0;
                results.innerHTML = '<p class="empty">No hay empleados que coincidan con los filtros.</p>';
                return;
            }
            const groupBy = filters.group.value;
            const pageCount = Math.ceil(filtered.length / EMPLOYEE_PAGE_SIZE);
            currentPage = Math.min(currentPage, pageCount - 1);
            const groupValue = function (person) {
                if (groupBy === "obra") return person.empresa_nombre || "Sin obra asignada";
                if (groupBy === "cargo") return person.cargo || "Cargo sin registrar";
                if (groupBy === "rol") return roleLabels[normalizeRole(person.rol_gesdoc)] ||
                    (person.rol_gesdoc ? person.rol_gesdoc : "Sin cuenta GesDoc");
                return "";
            };
            const groups = groupBy === "none" ? [["", filtered]] :
                Array.from(filtered.reduce(function (map, person) {
                    const key = groupValue(person);
                    if (!map.has(key)) map.set(key, []);
                    map.get(key).push(person);
                    return map;
                }, new Map()).entries()).sort(function (a, b) { return a[0].localeCompare(b[0], "es"); });
            const groupCounts = new Map(groups.map(function (group) { return [group[0], group[1].length]; }));
            const pageStart = currentPage * EMPLOYEE_PAGE_SIZE;
            const pageGroups = [];
            const pageEntries = [];
            groups.forEach(function (group) {
                group[1].forEach(function (person) {
                    pageEntries.push({ group: group[0], person: person });
                });
            });
            pageEntries.slice(pageStart, pageStart + EMPLOYEE_PAGE_SIZE).forEach(function (entry) {
                let pageGroup = pageGroups.find(function (group) { return group[0] === entry.group; });
                if (!pageGroup) {
                    pageGroup = [entry.group, []];
                    pageGroups.push(pageGroup);
                }
                pageGroup[1].push(entry.person);
            });
            results.className = "people-results " + (view === "list" ? "list-view" : "card-view");
            results.innerHTML = pageGroups.map(function (group) {
                return (groupBy === "none" ? "" : '<section class="employee-group"><h4>' + escapeHtml(group[0]) +
                    '<span>' + groupCounts.get(group[0]) + "</span></h4>") +
                    '<div class="employee-group-items">' + group[1].map(employeeCard).join("") + "</div>" +
                    (groupBy === "none" ? "" : "</section>");
            }).join("") + '<div class="people-pagination"><span class="muted">Registros ' +
                (pageStart + 1) + "–" + Math.min(pageStart + EMPLOYEE_PAGE_SIZE, filtered.length) +
                " de " + filtered.length + " · Página " + (currentPage + 1) + " de " + pageCount +
                '</span><div><button class="button secondary people-page" type="button" data-direction="-1" ' +
                (currentPage === 0 ? "disabled" : "") + '>Anterior</button> ' +
                '<button class="button secondary people-page" type="button" data-direction="1" ' +
                (currentPage >= pageCount - 1 ? "disabled" : "") + '>Siguiente</button></div></div>';
            results.querySelectorAll(".people-page").forEach(function (button) {
                button.addEventListener("click", function () {
                    currentPage += Number(button.dataset.direction);
                    renderList();
                });
            });
        }
        Object.keys(filters).forEach(function (key) {
            filters[key].addEventListener(key === "search" ? "input" : "change", function () {
                currentPage = 0;
                renderList();
            });
        });
        document.querySelectorAll("[data-view]").forEach(function (button) {
            button.addEventListener("click", function () {
                view = button.dataset.view;
                document.querySelectorAll("[data-view]").forEach(function (item) {
                    item.classList.toggle("active", item === button);
                });
                renderList();
            });
        });
        document.getElementById("toggle-new-employee").addEventListener("click", function () {
            document.getElementById("people-create").hidden = false;
            document.getElementById("employee-first-name").focus();
        });
        document.getElementById("cancel-new-employee").addEventListener("click", function () {
            document.getElementById("people-create").hidden = true;
        });
        installCreateForm("employee-form", "/empleados/", "Empleado creado. Ya puedes abrir su expediente.");
        installCreateForm("company-form", "/empresas/", "Obra o empresa creada.");
        renderList();
    }

    function personDocumentClass(type) {
        const value = String(type || "").toLowerCase();
        if (/contrat/.test(value)) return "contractual";
        if (/arl|eps|pension|afp|salud|seguridad social|afiliaci|planilla|compensaci/.test(value)) return "affiliation";
        return "personal";
    }

    function privateFileActions(path, title, previewLabel, filename) {
        const attributes = ' data-path="' + escapeHtml(path) + '" data-title="' +
            escapeHtml(title || "Archivo") + '"' +
            (filename ? ' data-filename="' + escapeHtml(filename) + '"' : "");
        return '<div class="private-file-actions"><button class="button secondary private-file-preview" type="button"' +
            attributes + ">" + escapeHtml(previewLabel || "Ver") +
            '</button><button class="button secondary private-file-download" type="button"' +
            attributes + '>Descargar</button></div>';
    }

    async function renderEmployeeDetail(employeeId, activeTab) {
        const [employee, documents, contracts, plans, deliveries, requests, companies] = await Promise.all([
            api("/empleados/" + employeeId + "/"), api("/documentos-empleado/"),
            api("/contratos/"), api("/planillas/"), api("/dotacion/entregas/"),
            api("/dotacion/solicitudes/"), api("/empresas/")
        ]);
        const personDocuments = documents.filter(function (item) { return Number(item.empleado) === Number(employeeId); });
        const personContracts = contracts.filter(function (item) { return Number(item.empleado) === Number(employeeId); });
        const personPlans = plans.filter(function (item) { return Number(item.empleado) === Number(employeeId); });
        const personDeliveries = deliveries.filter(function (item) { return Number(item.empleado) === Number(employeeId); });
        const personRequests = requests.filter(function (item) { return Number(item.empleado) === Number(employeeId); });
        const tabs = [
            ["resumen", "Resumen"], ["personales", "Documentos personales"],
            ["contractuales", "Documentos contractuales"],
            ["afiliaciones", "Seguridad social y afiliaciones"], ["dotacion", "Dotación"]
        ];
        const selectedTab = tabs.some(function (tab) { return tab[0] === activeTab; }) ? activeTab : "resumen";
        const name = [employee.nombres, employee.apellidos].filter(Boolean).join(" ");
        const companyOptions = companies.map(function (company) {
            return '<option value="' + escapeHtml(company.id) + '"' +
                (Number(company.id) === Number(employee.empresa_asignada) ? " selected" : "") + ">" +
                escapeHtml(company.nombre) + "</option>";
        }).join("");
        function employeeNavLink(tab, label, icon) {
            const active = selectedTab === tab;
            return '<a class="person-nav-link ' + (active ? "active" : "") + '" href="#persona/' +
                employeeId + "/" + tab + '" aria-label="' + escapeHtml(label) + '" title="' +
                escapeHtml(label) + '"><span class="person-nav-icon" aria-hidden="true">' + icon +
                '</span><span class="person-nav-label">' + escapeHtml(label) + "</span></a>";
        }
        const documentTabs = tabs.slice(1, 4);
        const userRole = roleLabels[currentUser.rol] || currentUser.rol;
        const userName = String(currentUser.nombre || currentUser.username || "Usuario GesDoc");
        const sidebar = '<aside class="person-detail-nav"><a class="brand person-nav-brand" href="#personas" aria-label="GesDoc, volver a empleados">' +
            '<span class="brand-mark">S</span><span><strong>SHALOM</strong><small>GESDOC</small></span></a>' +
            '<a class="person-back" href="#personas" aria-label="Volver a empleados" title="Volver a empleados">' +
            '<span class="person-nav-icon" aria-hidden="true">←</span><span class="person-nav-label">Volver a empleados</span></a>' +
            '<div class="person-nav-profile"><span class="avatar">' +
            escapeHtml((employee.nombres || "E")[0] + ((employee.apellidos || "")[0] || "")) +
            '</span><strong>' + escapeHtml(name) + '</strong><small>' +
            escapeHtml(employee.cargo || "Cargo sin registrar") + '</small></div>' +
            employeeNavLink("resumen", "Ficha del empleado", "F") +
            '<details class="person-nav-group" ' +
            (documentTabs.some(function (tab) { return tab[0] === selectedTab; }) ? "open" : "") + '>' +
            '<summary aria-label="Mostrar u ocultar documentos" title="Documentos">' +
            '<span class="person-nav-icon" aria-hidden="true">D</span><span class="person-nav-label">Documentos</span>' +
            '<span class="person-nav-chevron" aria-hidden="true"></span></summary><div class="person-nav-submenu">' +
            employeeNavLink("personales", "Documentos personales", "P") +
            employeeNavLink("contractuales", "Documentos contractuales", "C") +
            employeeNavLink("afiliaciones", "Planillas y afiliaciones", "A") +
            "</div></details>" +
            employeeNavLink("dotacion", "Dotación", "D") +
            '<button class="person-nav-collapse" id="person-nav-collapse" type="button" aria-expanded="true">' +
            '<span class="person-nav-icon" aria-hidden="true">«</span><span class="person-nav-label">Contraer menú</span></button>' +
            '<div class="person-nav-account"><span class="person-nav-account-initials" aria-hidden="true">' +
            escapeHtml(userName.trim().charAt(0).toUpperCase() || "U") +
            '</span><span class="person-nav-account-details"><strong>' +
            escapeHtml(userName) + "</strong><small>" +
            escapeHtml(userRole) + '</small></span><a class="person-nav-logout" href="/logout.php" ' +
            'aria-label="Salir de GesDoc" title="Salir de GesDoc">↗</a></div></aside>';
        sectionTitle.textContent = "EXPEDIENTE DEL EMPLEADO";
        pageTitle.textContent = name;
        pageDescription.textContent = (employee.cargo || "Cargo sin registrar") + " · " +
            (employee.empresa_nombre || "Sin obra asignada");
        pageDescription.hidden = false;
        pageStatus.className = "badge " + (employee.estado === "ACTIVO" ? "green" : "orange");
        pageStatus.textContent = employee.estado;
        pageStatus.hidden = false;
        let panel = "";
        if (selectedTab === "resumen") {
            panel = '<section class="grid"><article class="card span-12"><div class="people-toolbar"><div><h3>Datos del empleado</h3>' +
                '<p class="muted">Actualiza la información registrada en su ficha.</p></div></div>' +
                '<form id="person-profile-form"><div class="form-grid"><div class="field"><label>Empresa / obra</label><select name="empresa_asignada" required>' +
                companyOptions + '</select></div><div class="field"><label>Tipo de documento</label><input name="tipo_documento" value="' +
                escapeHtml(employee.tipo_documento) + '" required maxlength="20"></div><div class="field"><label>Número de documento</label><input name="numero_documento" value="' +
                escapeHtml(employee.numero_documento) + '" required maxlength="40"></div><div class="field"><label>Nombres</label><input name="nombres" value="' +
                escapeHtml(employee.nombres) + '" required maxlength="120"></div><div class="field"><label>Apellidos</label><input name="apellidos" value="' +
                escapeHtml(employee.apellidos) + '" required maxlength="120"></div><div class="field"><label>Cargo</label><input name="cargo" value="' +
                escapeHtml(employee.cargo || "") + '" maxlength="120"></div><div class="field"><label>Teléfono</label><input name="telefono" value="' +
                escapeHtml(employee.telefono || "") + '" maxlength="40"></div><div class="field"><label>Estado</label><select name="estado">' +
                ["ACTIVO", "INACTIVO", "RETIRADO"].map(function (status) {
                    return '<option' + (employee.estado === status ? " selected" : "") + ">" + status + "</option>";
                }).join("") + '</select></div><div class="field"><label>Contacto de emergencia</label><input name="contacto_emergencia_nombre" value="' +
                escapeHtml(employee.contacto_emergencia_nombre || "") + '" maxlength="160"></div><div class="field"><label>Teléfono de emergencia</label><input name="contacto_emergencia_telefono" value="' +
                escapeHtml(employee.contacto_emergencia_telefono || "") + '" maxlength="40"></div></div>' +
                '<div class="form-actions"><button class="button" type="submit">Guardar datos personales</button></div></form></article>' +
                '<article class="card span-12"><h3>Acceso GesDoc</h3><p class="muted">' +
                (employee.rol_gesdoc ? "Esta ficha está vinculada a una cuenta con rol " + escapeHtml(employee.rol_gesdoc) + "." :
                    "Esta ficha aún no está vinculada a una cuenta GesDoc.") +
                (currentUser.rol === "ADMIN" ? ' <a href="#cuentas">Administrar cuentas y correos</a>' : "") + "</p></article></section>";
        } else if (selectedTab === "personales") {
            const personalDocs = personDocuments.filter(function (item) { return personDocumentClass(item.tipo_documento) === "personal"; });
            panel = '<section class="grid"><article class="card span-12"><div class="people-toolbar"><div><h3>Documentos personales</h3>' +
                '<p class="muted">Identificación, certificados y otros documentos personales.</p></div></div>' +
                (personalDocs.length ? '<div class="table-wrap"><table><thead><tr><th>Documento</th><th>Tipo</th><th>Fecha</th><th>Vencimiento</th><th>Archivo</th></tr></thead><tbody>' +
                    personalDocs.map(function (item) {
                        return "<tr><td>" + escapeHtml(item.titulo) + "</td><td>" + escapeHtml(item.tipo_documento) +
                            "</td><td>" + escapeHtml(item.fecha_subida) + "</td><td>" + escapeHtml(item.fecha_vencimiento || "Sin vencimiento") +
                            "</td><td>" + privateFileActions(
                                "/documentos-empleado/" + item.id + "/archivo/", item.titulo
                            ) + "</td></tr>";
                    }).join("") + "</tbody></table></div>" : '<p class="empty">No hay documentos personales cargados.</p>') +
                '</article><article class="card span-12"><h3>Cargar documento personal</h3>' +
                '<form id="person-document-form"><input type="hidden" name="empleado" value="' + employeeId + '">' +
                '<div class="form-grid"><div class="field"><label>Tipo de documento</label><select name="tipo_documento"><option>Cédula</option><option>Certificado personal</option><option>Otro documento personal</option></select></div>' +
                '<div class="field"><label>Título</label><input name="titulo" required maxlength="180"></div><div class="field"><label>Fecha de vencimiento</label><input type="date" name="fecha_vencimiento"></div>' +
                '<div class="field"><label>Archivo</label><input type="file" name="archivo" required></div></div><div class="form-actions"><button class="button" type="submit">Cargar documento</button></div></form></article></section>';
        } else if (selectedTab === "contractuales") {
            panel = '<section class="grid"><article class="card span-12"><h3>Documentos contractuales</h3>' +
                (personContracts.length ? '<div class="table-wrap"><table><thead><tr><th>Tipo</th><th>Inicio</th><th>Finalización</th><th>Estado</th><th>Archivo</th></tr></thead><tbody>' +
                    personContracts.map(function (contract) {
                        return "<tr><td>" + escapeHtml(contract.tipo_contrato) + "</td><td>" + escapeHtml(contract.fecha_inicio) +
                            "</td><td>" + escapeHtml(contract.fecha_fin || "Indefinido") + '</td><td><span class="badge ' +
                            (contract.activo ? "green" : "orange") + '">' + (contract.activo ? "Activo" : "Finalizado") +
                            "</span></td><td>" + privateFileActions(
                                "/contratos/" + contract.id + "/archivo/",
                                "Contrato " + contract.tipo_contrato
                            ) + "</td></tr>";
                    }).join("") + "</tbody></table></div>" : '<p class="empty">No hay contratos registrados.</p>') +
                '</article><article class="card span-12"><h3>Registrar contrato</h3><form id="person-contract-form">' +
                '<input type="hidden" name="empleado" value="' + employeeId + '"><div class="form-grid">' +
                '<div class="field"><label>Tipo de contrato</label><input name="tipo_contrato" required maxlength="100"></div>' +
                '<div class="field"><label>Fecha de inicio</label><input type="date" name="fecha_inicio" required></div>' +
                '<div class="field"><label>Fecha de finalización</label><input type="date" name="fecha_fin"></div>' +
                '<div class="field"><label>Salario</label><input type="number" min="0" step="0.01" name="salario" required></div>' +
                '<div class="field"><label>Archivo del contrato</label><input type="file" name="archivo_contrato" required></div>' +
                '<div class="field full"><label>Observaciones</label><textarea name="observaciones"></textarea></div></div>' +
                '<div class="form-actions"><button class="button" type="submit">Guardar contrato</button></div></form></article></section>';
        } else if (selectedTab === "afiliaciones") {
            const affiliationDocs = personDocuments.filter(function (item) { return personDocumentClass(item.tipo_documento) === "affiliation"; });
            panel = '<section class="grid"><article class="card span-12"><h3>Seguridad social y afiliaciones</h3><p class="muted">Planillas y soportes de EPS, ARL, pensión, caja de compensación y demás afiliaciones.</p>' +
                (affiliationDocs.length ? '<div class="table-wrap"><table><thead><tr><th>Documento</th><th>Entidad / tipo</th><th>Vencimiento</th><th>Archivo</th></tr></thead><tbody>' +
                    affiliationDocs.map(function (item) {
                        return "<tr><td>" + escapeHtml(item.titulo) + "</td><td>" + escapeHtml(item.tipo_documento) +
                            "</td><td>" + escapeHtml(item.fecha_vencimiento || "Sin vencimiento") +
                            "</td><td>" + privateFileActions(
                                "/documentos-empleado/" + item.id + "/archivo/", item.titulo
                            ) + "</td></tr>";
                    }).join("") + "</tbody></table></div>" : '<p class="empty">No hay soportes de afiliación cargados.</p>') +
                '</article><article class="card span-12"><h3>Planillas de seguridad social</h3>' +
                (personPlans.length ? '<div class="table-wrap"><table><thead><tr><th>Periodo</th><th>Número</th><th>Fecha de pago</th><th>Comprobante</th></tr></thead><tbody>' +
                    personPlans.map(function (plan) {
                        return "<tr><td>" + escapeHtml(plan.mes + "/" + plan.anio) + "</td><td>" + escapeHtml(plan.numero_planilla) +
                            "</td><td>" + escapeHtml(plan.fecha_pago) + "</td><td>" +
                            privateFileActions(
                                "/planillas/" + plan.id + "/archivo/",
                                "Planilla " + plan.mes + "/" + plan.anio,
                                "Ver comprobante"
                            ) + "</td></tr>";
                    }).join("") + "</tbody></table></div>" : '<p class="empty">No hay planillas de seguridad social cargadas.</p>') +
                '</article><article class="card span-12"><h3>Cargar soporte de afiliación</h3><form id="affiliation-document-form">' +
                '<input type="hidden" name="empleado" value="' + employeeId + '"><div class="form-grid"><div class="field"><label>Tipo</label><select name="tipo_documento"><option>EPS</option><option>ARL</option><option>Fondo de pensiones</option><option>Caja de compensación</option><option>Afiliación a seguridad social</option><option>Otro soporte de afiliación</option></select></div>' +
                '<div class="field"><label>Título</label><input name="titulo" required maxlength="180"></div><div class="field"><label>Vencimiento (si aplica)</label><input type="date" name="fecha_vencimiento"></div>' +
                '<div class="field"><label>Archivo</label><input type="file" name="archivo" required></div></div><div class="form-actions"><button class="button" type="submit">Cargar soporte</button></div></form></article>' +
                '<article class="card span-12"><h3>Cargar planilla</h3><form id="person-plan-form"><input type="hidden" name="empleado" value="' + employeeId + '">' +
                '<div class="form-grid"><div class="field"><label>Año</label><input type="number" name="anio" min="2000" max="2200" required></div>' +
                '<div class="field"><label>Mes</label><input type="number" name="mes" min="1" max="12" required></div><div class="field"><label>Número de planilla</label><input name="numero_planilla" required maxlength="80"></div>' +
                '<div class="field"><label>Fecha de pago</label><input type="date" name="fecha_pago" required></div><div class="field"><label>Comprobante PDF</label><input type="file" name="comprobante_pdf" accept="application/pdf" required></div></div>' +
                '<div class="form-actions"><button class="button" type="submit">Cargar planilla</button></div></form></article></section>';
        } else {
            const shirt = employee.talla_camisa || "";
            const pants = employee.talla_pantalon || "";
            panel = '<section class="grid"><article class="card span-12"><div class="people-toolbar"><div><h3>Datos actuales de dotación</h3>' +
                '<p class="muted">Las tallas guardadas se tendrán en cuenta para la próxima dotación.</p></div>' +
                '<button class="button" id="open-person-sizes" type="button">Actualizar datos de dotación</button></div>' +
                '<div class="person-sizes"><div><span>Talla de camisa</span><strong>' + escapeHtml(shirt || "Sin registrar") +
                '</strong></div><div><span>Talla de pantalón</span><strong>' + escapeHtml(pants || "Sin registrar") + "</strong></div></div>" +
                '</article><article class="card span-12"><h3>Historial de entregas</h3>' +
                (personDeliveries.length ? '<div class="table-wrap"><table><thead><tr><th>Fecha</th><th>Elemento</th><th>Cantidad</th><th>Tallas entregadas</th><th>Reposición sugerida</th><th>Estado</th><th>Observación</th></tr></thead><tbody>' +
                    personDeliveries.map(function (delivery) {
                        return "<tr><td>" + escapeHtml(delivery.fecha) + "</td><td>" + escapeHtml(delivery.item) +
                            "</td><td>" + escapeHtml(delivery.cantidad) + "</td><td>" +
                            escapeHtml([delivery.talla_camisa && "Camisa " + delivery.talla_camisa, delivery.talla_pantalon && "Pantalón " + delivery.talla_pantalon].filter(Boolean).join(" · ") || "—") +
                            "</td><td>" + escapeHtml(delivery.fecha_vencimiento || "—") + "</td><td>" +
                            escapeHtml(delivery.estado) + "</td><td>" + escapeHtml(delivery.observacion || "—") + "</td></tr>";
                    }).join("") + "</tbody></table></div>" : '<p class="empty">No hay entregas registradas para esta persona.</p>') +
                '</article><article class="card span-12"><h3>Solicitudes de dotación</h3>' +
                (personRequests.length ? '<div class="collaborator-requests">' + personRequests.map(function (request) {
                    const review = request.estado === "PENDIENTE" ?
                        '<div class="person-request-actions"><button class="button secondary person-review" data-id="' + request.id + '" data-state="APROBADA">Aprobar</button>' +
                        '<button class="button secondary person-review" data-id="' + request.id + '" data-state="RECHAZADA">Rechazar</button></div>' : "";
                    return '<div class="collaborator-request"><div><strong>' + escapeHtml(request.tipo_solicitud) +
                        '</strong><span class="badge orange">' + escapeHtml(request.estado) + "</span></div><p>" +
                        escapeHtml(request.detalle || [
                            request.talla_camisa_solicitada && "Camisa " + request.talla_camisa_solicitada,
                            request.talla_pantalon_solicitada && "Pantalón " + request.talla_pantalon_solicitada
                        ].filter(Boolean).join(" · ") || "Solicitud de dotación") +
                            '</p><small>' + escapeHtml(request.observacion || "") + "</small>" +
                            (request.respuesta ? '<p class="request-response"><strong>Respuesta de Gestión Humana:</strong> ' +
                                escapeHtml(request.respuesta) + "</p>" : "") + review + "</div>";
                }).join("") + "</div>" : '<p class="empty">No hay solicitudes pendientes ni anteriores.</p>') +
                '</article><article class="card span-12"><h3>Registrar entrega de dotación / EPP</h3><form id="person-delivery-form">' +
                '<input type="hidden" name="empleado" value="' + employeeId + '"><div class="form-grid"><div class="field"><label>Fecha</label><input type="date" name="fecha" required></div>' +
                '<div class="field"><label>Elemento / descripción</label><input name="item" required maxlength="180"></div><div class="field"><label>Cantidad</label><input type="number" min="1" name="cantidad" value="1" required></div>' +
                '<div class="field"><label>Vigencia sugerida (días)</label><input type="number" min="1" max="3650" name="vigencia_dias" value="120" required><small>Valor inicial editable según el elemento entregado.</small></div>' +
                '<div class="field"><label>Talla de camisa entregada</label><input name="talla_camisa" maxlength="20" value="' + escapeHtml(shirt) + '"></div>' +
                '<div class="field"><label>Talla de pantalón entregada</label><input name="talla_pantalon" maxlength="20" value="' + escapeHtml(pants) + '"></div>' +
                '<div class="field"><label>Estado</label><select name="estado"><option>ENTREGADO</option><option>ASIGNADO</option><option>DEVUELTO</option><option>DADO_DE_BAJA</option></select></div>' +
                '<div class="field full"><label>Observación</label><textarea name="observacion" maxlength="1500"></textarea></div></div>' +
                '<div class="form-actions"><button class="button" type="submit">Registrar entrega</button></div></form></article></section>' +
                '<dialog id="person-sizes-dialog"><div class="commercial-dialog-heading"><h2>Actualizar datos de dotación</h2>' +
                '<button class="button secondary" type="button" id="close-person-sizes">Cerrar</button></div><p class="muted">Estos datos se usarán como referencia para la próxima dotación.</p>' +
                '<form id="person-sizes-form"><div class="form-grid"><div class="field"><label>Talla de camisa</label><select name="talla_camisa">' +
                ["", "XS", "S", "M", "L", "XL", "XXL"].map(function (value) {
                    return '<option value="' + value + '"' + (value === shirt ? " selected" : "") + ">" +
                        (value || "Selecciona…") + "</option>";
                }).join("") + '</select></div><div class="field"><label>Talla de pantalón</label><select name="talla_pantalon">' +
                ["", "28", "30", "32", "34", "36", "38", "40"].map(function (value) {
                    return '<option value="' + value + '"' + (value === pants ? " selected" : "") + ">" + (value || "Selecciona…") + "</option>";
                }).join("") + '</select></div></div><div class="form-actions"><button class="button" type="submit">Guardar datos nuevos</button></div></form></dialog>' +
                '<dialog class="request-review-dialog" id="request-review-dialog"><div class="commercial-dialog-heading"><h2 id="request-review-title">Revisar solicitud</h2>' +
                '<button class="button secondary" type="button" id="close-request-review">Cerrar</button></div>' +
                '<p class="muted" id="request-review-help"></p><form id="request-review-form">' +
                '<input type="hidden" name="solicitud_id"><input type="hidden" name="estado">' +
                '<div class="field"><label for="request-review-response">Nota de respuesta</label>' +
                '<textarea id="request-review-response" name="respuesta" maxlength="1500"></textarea></div>' +
                '<div class="form-actions"><button class="button" type="submit" id="request-review-submit">Enviar</button></div></form></dialog>';
        }
        content.innerHTML = '<div class="person-workspace">' + sidebar + '<section class="person-detail-main">' +
            '<div class="person-detail-content">' + panel + "</div></section></div>";

        const sidebarCollapse = document.getElementById("person-nav-collapse");
        sidebarCollapse.addEventListener("click", function () {
            const collapsed = document.body.classList.toggle("employee-sidebar-collapsed");
            const label = collapsed ? "Expandir menú" : "Contraer menú";
            sidebarCollapse.setAttribute("aria-expanded", String(!collapsed));
            sidebarCollapse.setAttribute("aria-label", label);
            sidebarCollapse.title = label;
            sidebarCollapse.querySelector(".person-nav-label").textContent = label;
            sidebarCollapse.querySelector(".person-nav-icon").textContent = collapsed ? "»" : "«";
        });

        const createForms = [
            ["person-document-form", "/documentos-empleado/", "Documento personal cargado."],
            ["affiliation-document-form", "/documentos-empleado/", "Soporte de afiliación cargado."],
            ["person-contract-form", "/contratos/", "Contrato registrado."],
            ["person-plan-form", "/planillas/", "Planilla cargada."],
            ["person-delivery-form", "/dotacion/entregas/", "Entrega de dotación registrada."]
        ];
        createForms.forEach(function (item) { installCreateForm(item[0], item[1], item[2]); });
        const profileForm = document.getElementById("person-profile-form");
        if (profileForm) {
            profileForm.addEventListener("submit", async function (event) {
                event.preventDefault();
                const submit = profileForm.querySelector('button[type="submit"]');
                submit.disabled = true;
                try {
                    const payload = Object.fromEntries(new FormData(profileForm).entries());
                    await api("/empleados/" + employeeId + "/", { method: "PATCH", body: JSON.stringify(payload) });
                    toast("Datos del empleado guardados.");
                    await renderEmployeeDetail(employeeId, selectedTab);
                } catch (error) {
                    toast(error.message, true);
                    submit.disabled = false;
                }
            });
        }

        const sizesDialog = document.getElementById("person-sizes-dialog");
        if (sizesDialog) {
            document.getElementById("open-person-sizes").addEventListener("click", function () { sizesDialog.showModal(); });
            document.getElementById("close-person-sizes").addEventListener("click", function () { sizesDialog.close(); });
            document.getElementById("person-sizes-form").addEventListener("submit", async function (event) {
                event.preventDefault();
                const form = event.currentTarget;
                const submit = form.querySelector('button[type="submit"]');
                submit.disabled = true;
                try {
                    const payload = Object.fromEntries(new FormData(form).entries());
                    await api("/empleados/" + employeeId + "/", { method: "PATCH", body: JSON.stringify(payload) });
                    sizesDialog.close();
                    toast("¡Datos de dotación aprobados y guardados! Se tendrán en cuenta para la próxima dotación.");
                    await renderEmployeeDetail(employeeId, selectedTab);
                } catch (error) {
                    toast(error.message, true);
                    submit.disabled = false;
                }
            });
        }
        const reviewDialog = document.getElementById("request-review-dialog");
        if (reviewDialog) {
            const reviewForm = document.getElementById("request-review-form");
            const responseField = document.getElementById("request-review-response");
            const reviewTitle = document.getElementById("request-review-title");
            const reviewHelp = document.getElementById("request-review-help");
            const reviewSubmit = document.getElementById("request-review-submit");
            document.getElementById("close-request-review").addEventListener("click", function () {
                reviewDialog.close();
            });
            document.querySelectorAll(".person-review").forEach(function (button) {
                button.addEventListener("click", function () {
                    const isRejection = button.dataset.state === "RECHAZADA";
                    reviewForm.elements.solicitud_id.value = button.dataset.id;
                    reviewForm.elements.estado.value = button.dataset.state;
                    responseField.value = "";
                    responseField.required = isRejection;
                    reviewTitle.textContent = isRejection ? "Rechazar solicitud" : "Aprobar solicitud";
                    reviewHelp.textContent = isRejection ?
                        "Indica el motivo del rechazo. La nota es obligatoria." :
                        "Puedes agregar una nota para acompañar la aprobación.";
                    reviewSubmit.textContent = isRejection ? "Enviar rechazo" : "Enviar aprobación";
                    reviewDialog.showModal();
                    responseField.focus();
                });
            });
            reviewForm.addEventListener("submit", async function (event) {
                event.preventDefault();
                const submit = reviewForm.querySelector('button[type="submit"]');
                submit.disabled = true;
                try {
                    const payload = Object.fromEntries(new FormData(reviewForm).entries());
                    payload.respuesta = payload.respuesta.trim();
                    if (payload.estado === "RECHAZADA" && !payload.respuesta) {
                        toast("Escribe el motivo del rechazo.", true);
                        responseField.focus();
                        return;
                    }
                    await api("/dotacion/solicitudes/" + payload.solicitud_id + "/", {
                        method: "PATCH",
                        body: JSON.stringify({ estado: payload.estado, respuesta: payload.respuesta })
                    });
                    reviewDialog.close();
                    toast(payload.estado === "APROBADA" ? "Solicitud aprobada." : "Solicitud rechazada.");
                    await renderEmployeeDetail(employeeId, selectedTab);
                } catch (error) {
                    toast(error.message, true);
                } finally {
                    submit.disabled = false;
                }
            });
        }
    }

    function collaboratorDate(value) {
        if (!value) return "No registrado";
        const date = new Date(value.length === 10 ? value + "T00:00:00" : value);
        return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat("es-CO").format(date);
    }

    function collaboratorHeading(heading, description) {
        return pageHeading(heading, description);
    }

    function bindCollaboratorTheme() {
        const button = collaboratorTheme;
        if (button.dataset.bound) return;
        button.dataset.bound = "true";
        function updateThemeButton() {
            const dark = document.body.dataset.theme === "dark";
            button.textContent = dark ? "☀" : "☾";
            button.setAttribute("aria-label", dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro");
            button.title = dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro";
        }
        updateThemeButton();
        button.addEventListener("click", function () {
            const theme = document.body.dataset.theme === "dark" ? "light" : "dark";
            document.body.dataset.theme = theme;
            try { localStorage.setItem("gesdoc-colaborador-tema", theme); } catch (_) {}
            updateThemeButton();
        });
    }

    function collaboratorDocumentData(documents, contracts, plans) {
        return documents.map(function (doc) {
            const type = String(doc.tipo_documento || "").toLowerCase();
            const category = /certific/.test(type) ? "Certificados" :
                (/planilla|seguridad social/.test(type) ? "Planillas" :
                    (/contrat/.test(type) ? "Contratos" :
                        (/documento|identidad|c[eé]dula|personal/.test(type) ? "Personales" : "Otros")));
            return {
                id: doc.id, title: doc.titulo, type: doc.tipo_documento, date: doc.fecha_subida,
                expiry: doc.fecha_vencimiento, category: category,
                path: "/documentos-empleado/" + doc.id + "/archivo/"
            };
        }).concat(contracts.map(function (contract) {
            return {
                id: contract.id, title: "Contrato · " + contract.tipo_contrato, type: "Contrato",
                date: contract.fecha_inicio, expiry: contract.fecha_fin, category: "Contratos",
                path: "/contratos/" + contract.id + "/archivo/"
            };
        }), plans.map(function (plan) {
            return {
                id: plan.id, title: "Planilla " + plan.mes + "/" + plan.anio, type: "Seguridad social",
                date: plan.fecha_pago, expiry: "", category: "Planillas",
                path: "/planillas/" + plan.id + "/archivo/"
            };
        }));
    }

    function collaboratorDocumentCards(items, filter, query) {
        const visible = items.filter(function (item) {
            return (filter === "Todos" || item.category === filter) &&
                (!query || [item.title, item.type, item.date].join(" ").toLowerCase().includes(query));
        });
        if (!visible.length) return '<p class="empty">' +
            (items.length ? "No hay documentos que coincidan con la búsqueda." : "Aún no tienes documentos disponibles.") + "</p>";
        return '<div class="collaborator-docs">' + visible.map(function (item) {
            return '<article class="collaborator-doc"><div><span class="badge orange">' + escapeHtml(item.category) +
                '</span><h3>' + escapeHtml(item.title) + '</h3><p class="muted">' + escapeHtml(item.type) +
                '</p><p class="collaborator-doc-meta">Fecha: ' + escapeHtml(collaboratorDate(item.date)) +
                (item.expiry ? " · Vence: " + escapeHtml(collaboratorDate(item.expiry)) : "") +
                '</p></div>' + privateFileActions(item.path, item.title) + '</article>';
        }).join("") + "</div>";
    }

    async function collaboratorData(includeDotation) {
        const requests = [
            api("/documentos-empleado/"), api("/contratos/"), api("/planillas/")
        ];
        if (includeDotation) {
            requests.push(api("/dotacion/entregas/"), api("/dotacion/solicitudes/"));
        }
        if (currentUser.empleado_id) requests.push(api("/empleados/" + currentUser.empleado_id + "/"));
        const results = await Promise.all(requests);
        return {
            documents: results[0], contracts: results[1], plans: results[2],
            deliveries: includeDotation ? results[3] : [],
            requests: includeDotation ? results[4] : [],
            employee: currentUser.empleado_id ? results[includeDotation ? 5 : 3] : currentUser.empleado
        };
    }

    async function renderCollaboratorHome() {
        const [data, deliveries] = await Promise.all([
            collaboratorData(false), api("/dotacion/entregas/")
        ]);
        data.deliveries = deliveries;
        const employee = data.employee;
        const contract = data.contracts.find(function (item) { return item.activo; }) || data.contracts[0];
        const latestDelivery = data.deliveries[0];
        const fullName = employee ? [employee.nombres, employee.apellidos].filter(Boolean).join(" ") : currentUser.nombre;
        const documentCount = data.documents.length + data.contracts.length + data.plans.length;
        const info = [
            ["Documento de identidad", employee && employee.numero_documento],
            ["Correo corporativo", currentUser.correo],
            ["Teléfono", employee && employee.telefono],
            ["Cargo", employee && employee.cargo],
            ["Empresa", employee && (employee.empresa_nombre || employee.empresa)],
            ["Estado", employee && employee.estado],
            ["Fecha de ingreso", contract && contract.fecha_inicio],
            ["Tipo de contrato", contract && contract.tipo_contrato],
            ["Fin del contrato", contract && contract.fecha_fin],
            ["Talla de camisa", employee && employee.talla_camisa],
            ["Talla de pantalón", employee && employee.talla_pantalon]
        ];
        const profile = '<article class="card collaborator-profile span-12"><div class="avatar">' +
            escapeHtml((fullName.split(" ")[0] || "C")[0] + ((fullName.split(" ")[1] || "")[0] || "")) +
            '</div><div><h2>' + escapeHtml(fullName) + '</h2><p>' +
            escapeHtml([employee && employee.cargo, employee && (employee.empresa_nombre || employee.empresa)].filter(Boolean).join(" · ") ||
                "Tu información de colaborador") + "</p></div></article>";
        const infoCards = info.map(function (item) {
            return '<div class="collaborator-info"><span>' + escapeHtml(item[0]) + "</span><strong>" +
                escapeHtml(item[1] || "No registrado") + "</strong></div>";
        }).join("");
        content.innerHTML = collaboratorHeading("Mi portal", "Tus datos personales, laborales y la información de tu dotación.") +
            '<section class="grid"><div class="collaborator-stats span-12">' +
            '<article class="card collaborator-stat"><strong>' + documentCount + '</strong><span>Documentos disponibles</span><a href="#documentos">Ver documentos</a></article>' +
            '<article class="card collaborator-stat"><strong>' + data.deliveries.length + '</strong><span>Entregas de dotación</span><a href="#dotacion">Ver mi dotación</a></article>' +
            '<article class="card collaborator-stat"><strong>' + escapeHtml(latestDelivery ? collaboratorDate(latestDelivery.fecha) : "—") +
            '</strong><span>Última entrega recibida</span></article>' +
            '<article class="card collaborator-stat"><strong>' + escapeHtml(contract && contract.fecha_fin ? collaboratorDate(contract.fecha_fin) : "—") +
            '</strong><span>Fin del contrato</span></article></div>' + profile +
            '<article class="card span-8"><h3>Datos básicos</h3><p class="muted">Información registrada en tu ficha de colaborador.</p>' +
            '<div class="collaborator-info-grid">' + infoCards + '</div></article>' +
            '<article class="card span-4"><h3>Tallas actuales</h3><p class="muted">Tallas vigentes registradas en el sistema.</p>' +
            '<div class="collaborator-sizes"><div><strong>' + escapeHtml(employee && employee.talla_camisa || "—") +
            '</strong><span>Camisa</span></div><div><strong>' + escapeHtml(employee && employee.talla_pantalon || "—") +
            '</strong><span>Pantalón</span></div></div><p class="muted collaborator-help">Para actualizar tus tallas o solicitar un elemento, ingresa a Mi dotación.</p>' +
            '<a class="button" href="#dotacion">Ir a Mi dotación</a></article></section>';
        bindCollaboratorTheme();
    }

    async function renderMyDocuments() {
        const data = await collaboratorData(false);
        const items = collaboratorDocumentData(data.documents, data.contracts, data.plans);
        content.innerHTML = collaboratorHeading("Mis documentos", "Consulta y descarga tus documentos personales, contratos y planillas.") +
            '<section class="grid"><article class="card span-12"><div class="collaborator-document-tools">' +
            '<input class="search-input" id="collaborator-search" type="search" placeholder="Buscar un documento…" aria-label="Buscar documentos">' +
            '<div class="collaborator-filters" role="group" aria-label="Filtrar documentos">' +
            ["Todos", "Personales", "Contratos", "Planillas", "Certificados", "Otros"].map(function (filter, index) {
                return '<button type="button" class="button secondary collaborator-filter' + (index === 0 ? " active" : "") +
                    '" data-filter="' + filter + '">' + filter + "</button>";
            }).join("") + '</div></div><div id="collaborator-document-list">' +
            collaboratorDocumentCards(items, "Todos", "") + "</div></article></section>";
        bindCollaboratorTheme();
        let filter = "Todos";
        const list = document.getElementById("collaborator-document-list");
        const search = document.getElementById("collaborator-search");
        function updateList() {
            list.innerHTML = collaboratorDocumentCards(items, filter, search.value.trim().toLowerCase());
        }
        search.addEventListener("input", updateList);
        document.querySelectorAll(".collaborator-filter").forEach(function (button) {
            button.addEventListener("click", function () {
                filter = button.dataset.filter;
                document.querySelectorAll(".collaborator-filter").forEach(function (item) {
                    item.classList.toggle("active", item === button);
                });
                updateList();
            });
        });
    }

    async function renderCollaboratorDotation() {
        const [deliveries, requests] = await Promise.all([
            api("/dotacion/entregas/"), api("/dotacion/solicitudes/")
        ]);
        const distinctItems = new Set(deliveries.map(function (item) { return item.item; })).size;
        content.innerHTML = collaboratorHeading("Mi dotación", "Historial de dotación y elementos de protección personal entregados.") +
            '<section class="grid"><div class="collaborator-stats span-12">' +
            '<article class="card collaborator-stat"><strong>' + deliveries.length + '</strong><span>Entregas registradas</span></article>' +
            '<article class="card collaborator-stat"><strong>' + escapeHtml(deliveries[0] ? collaboratorDate(deliveries[0].fecha) : "—") +
            '</strong><span>Última entrega</span></article><article class="card collaborator-stat"><strong>' + distinctItems +
            '</strong><span>Elementos distintos</span></article></div>' +
            '<article class="card span-12"><div class="collaborator-section-heading"><div><h3>Historial de entregas de dotación y EPP</h3>' +
            '<p class="muted">Revisa la fecha, el elemento, la cantidad y el estado de cada entrega.</p></div>' +
            '<button class="button" type="button" id="open-request">Solicitar cambio o dotación</button></div>' +
            (deliveries.length ? '<div class="collaborator-deliveries">' + deliveries.map(function (delivery) {
                return '<article class="collaborator-delivery"><div><span class="badge">' + escapeHtml(delivery.estado) +
                    '</span><h3>' + escapeHtml(delivery.item) + '</h3><p class="muted">Entregada: ' +
                    escapeHtml(collaboratorDate(delivery.fecha)) + ' · Reposición sugerida: ' +
                    escapeHtml(delivery.fecha_vencimiento || "No definida") +
                    '</p></div><strong>Cant. ' + escapeHtml(delivery.cantidad) +
                    (delivery.talla_camisa || delivery.talla_pantalon ? '<span>Tallas: ' +
                        escapeHtml([delivery.talla_camisa && "Camisa " + delivery.talla_camisa, delivery.talla_pantalon && "Pantalón " + delivery.talla_pantalon].filter(Boolean).join(" · ")) +
                        "</span>" : "") + "</strong></article>";
            }).join("") + "</div>" : '<p class="empty">Aún no tienes entregas registradas.</p>') + '</article>' +
            '<article class="card span-12"><h3>Mis solicitudes</h3>' +
            (requests.length ? '<div class="collaborator-requests">' + requests.map(function (request) {
                return '<div class="collaborator-request"><div><strong>' +
                    escapeHtml(request.tipo_solicitud === "CAMBIO_TALLA" ? "Cambio de talla" : "Dotación / reposición") +
                    '</strong><span class="badge orange">' + escapeHtml(request.estado) + '</span></div><p>' +
                    escapeHtml(request.detalle || [
                        request.talla_camisa_solicitada && "Camisa " + request.talla_camisa_solicitada,
                        request.talla_pantalon_solicitada && "Pantalón " + request.talla_pantalon_solicitada
                    ].filter(Boolean).join(" · ") || "Solicitud de cambio de talla") + '</p><small>Solicitada: ' +
                    escapeHtml(collaboratorDate(request.solicitada_en)) + '</small>' +
                    (request.respuesta ? "<p>Respuesta: " + escapeHtml(request.respuesta) + "</p>" : "") + "</div>";
            }).join("") + "</div>" : '<p class="empty">Todavía no has enviado solicitudes.</p>') + '</article></section>' +
            '<dialog id="collaborator-request-dialog"><div class="commercial-dialog-heading"><h2>Actualizar datos de dotación</h2>' +
            '<button class="button secondary" type="button" id="close-request" aria-label="Cerrar">Cerrar</button></div>' +
            '<p class="muted">El equipo de Gestión Humana revisará tu solicitud.</p><form id="collaborator-request-form">' +
            '<div class="form-grid"><div class="field"><label for="request-type">Tipo de solicitud</label><select id="request-type" name="tipo_solicitud">' +
            '<option value="CAMBIO_TALLA">Cambio de talla</option><option value="DOTACION">Dotación / reposición</option></select></div>' +
            '<div class="field collaborator-item-field" hidden><label for="request-item">Elemento solicitado</label><select id="request-item" name="detalle">' +
            '<option value="">Selecciona un elemento…</option><option>Camisa de dotación</option><option>Pantalón de dotación</option>' +
            '<option>Botas de seguridad</option><option>Casco de seguridad</option><option>Guantes de trabajo</option>' +
            '<option>Chaleco reflectivo</option><option>Gafas de protección</option><option>Otro elemento</option></select></div>' +
            '<div class="field"><label for="shirt-size">Nueva talla de camisa</label><select id="shirt-size" name="talla_camisa_solicitada">' +
            '<option value="">Sin cambio</option><option>XS</option><option>S</option><option>M</option><option>L</option><option>XL</option><option>XXL</option></select></div>' +
            '<div class="field"><label for="pants-size">Nueva talla de pantalón</label><select id="pants-size" name="talla_pantalon_solicitada">' +
            '<option value="">Sin cambio</option><option>28</option><option>30</option><option>32</option><option>34</option><option>36</option><option>38</option><option>40</option></select></div>' +
            '<div class="field collaborator-item-field" hidden><label for="request-quantity">Cantidad</label><input id="request-quantity" type="number" min="1" max="10" value="1"></div>' +
            '<div class="field full"><label for="request-observation">Observaciones</label><textarea id="request-observation" name="observacion" maxlength="1500"></textarea></div></div>' +
            '<div class="form-actions"><button class="button" type="submit">Enviar solicitud</button></div></form></dialog>';
        bindCollaboratorTheme();
        const dialog = document.getElementById("collaborator-request-dialog");
        const form = document.getElementById("collaborator-request-form");
        const type = document.getElementById("request-type");
        const itemFields = document.querySelectorAll(".collaborator-item-field");
        document.getElementById("open-request").addEventListener("click", function () { dialog.showModal(); });
        document.getElementById("close-request").addEventListener("click", function () { dialog.close(); });
        type.addEventListener("change", function () {
            const isDotation = type.value === "DOTACION";
            itemFields.forEach(function (field) {
                field.hidden = !isDotation;
                const input = field.querySelector("select, input");
                if (input) input.required = isDotation;
            });
        });
        type.dispatchEvent(new Event("change"));
        form.addEventListener("submit", async function (event) {
            event.preventDefault();
            const submit = form.querySelector('button[type="submit"]');
            const formData = new FormData(form);
            const isDotation = type.value === "DOTACION";
            const payload = {
                tipo_solicitud: type.value,
                talla_camisa_solicitada: formData.get("talla_camisa_solicitada"),
                talla_pantalon_solicitada: formData.get("talla_pantalon_solicitada"),
                detalle: isDotation ? formData.get("detalle") + " (cantidad: " + document.getElementById("request-quantity").value + ")" : "",
                observacion: formData.get("observacion")
            };
            submit.disabled = true;
            try {
                await api("/dotacion/solicitudes/", { method: "POST", body: JSON.stringify(payload) });
                dialog.close();
                toast("Tu solicitud fue enviada a Gestión Humana.");
                await renderCollaboratorDotation();
            } catch (error) {
                toast(error.message, true);
            } finally {
                submit.disabled = false;
            }
        });
    }

    async function renderCompanyDocuments() {
        const docs = await api("/documentos-empresa/");
        content.innerHTML = pageHeading("Archivo corporativo", "Documentos institucionales disponibles para gestión.") +
            '<section class="grid"><article class="card span-12"><h3>Documentos de empresa</h3>' +
            table(["Título", "Categoría", "Descripción", "Vencimiento", "Archivo"], docs.map(function (doc) {
                return [escapeHtml(doc.titulo), escapeHtml(doc.categoria), escapeHtml(doc.descripcion),
                    escapeHtml(doc.fecha_vencimiento || "Sin vencimiento"),
                    privateFileActions(
                        "/documentos-empresa/" + doc.id + "/archivo/",
                        doc.titulo
                    )];
            }), "No hay documentos corporativos disponibles.") + '</article>' +
            '<details class="section-disclosure span-12"><summary>Cargar documento corporativo</summary><div class="grid disclosure-grid">' +
            '<article class="card span-12"><h3>Nuevo documento</h3>' +
            '<form id="company-document-form"><div class="form-grid"><div class="field"><label>Categoría</label><input name="categoria" required maxlength="100"></div>' +
            '<div class="field"><label>Título</label><input name="titulo" required maxlength="180"></div>' +
            '<div class="field"><label>Vencimiento</label><input type="date" name="fecha_vencimiento"></div>' +
            '<div class="field"><label>Archivo</label><input type="file" name="archivo" required></div>' +
            '<div class="field full"><label>Descripción</label><textarea name="descripcion"></textarea></div></div>' +
            '<div class="form-actions"><button class="button" type="submit">Guardar documento</button></div></form></article></div></details></section>';
        installCreateForm("company-document-form", "/documentos-empresa/", "Documento corporativo cargado.");
    }

    async function renderActivities() {
        const items = await api("/actividad/");
        content.innerHTML = pageHeading("Registro de actividad", "Trazabilidad de cambios realizados en GesDoc.") +
            '<section class="grid"><article class="card span-12"><h3>Actividad reciente</h3>' +
            table(["Fecha", "Usuario", "Acción", "Entidad", "Registro"], items.map(function (item) {
                return [escapeHtml(item.fecha), escapeHtml(item.usuario_nombre || "Sistema"), escapeHtml(item.accion),
                    escapeHtml(item.entidad), escapeHtml(item.registro_id)];
            }), "No hay actividad registrada.") + "</article></section>";
    }

    function commercialItems(response) {
        const limit = Number(response && response.limit);
        const offset = Number(response && response.offset);
        const total = Number(response && response.total);
        if (!response || !Array.isArray(response.data) ||
            !Number.isInteger(limit) || limit < 1 || limit > 100 ||
            !Number.isInteger(offset) || offset < 0 ||
            !Number.isInteger(total) || total < 0) {
            throw new Error("La API de Shalom Biladi devolvió una lista o paginación inválida.");
        }
        return response.data;
    }

    async function commercialList(resource) {
        const filters = commercialFilters[resource] || {};
        const params = new URLSearchParams({
            limit: String(COMMERCIAL_PAGE_SIZE),
            offset: String(commercialOffsets[resource])
        });
        Object.keys(filters).forEach(function (key) {
            if (filters[key] !== "") params.set(key, filters[key]);
        });
        let response = await api("/comercial/" + resource + "/?" + params.toString());
        commercialItems(response);
        const total = Number(response.total);
        const offset = Number(response.offset);
        const limit = Number(response.limit);
        if (offset > 0 && offset >= total) {
            commercialOffsets[resource] = total ?
                Math.floor((total - 1) / limit) * limit : 0;
            const refreshedParams = new URLSearchParams(params);
            refreshedParams.set("offset", String(commercialOffsets[resource]));
            response = await api("/comercial/" + resource + "/?" + refreshedParams.toString());
            commercialItems(response);
        }
        return response;
    }

    function commercialPager(resource, response) {
        const limit = Number(response.limit);
        const offset = Number(response.offset);
        const total = Number(response.total);
        const count = commercialItems(response).length;
        const first = total ? offset + 1 : 0;
        const last = Math.min(offset + count, total);
        const pages = Math.ceil(total / limit);
        const page = total ? Math.floor(offset / limit) + 1 : 0;
        return '<div class="form-actions commercial-pager"><span class="muted">Registros ' +
            first + "–" + last + " de " + total + (total ? " · Página " + page + " de " + pages : "") +
            '</span><div><button class="button secondary commercial-page" data-resource="' + resource +
            '" data-direction="-1" ' + (offset === 0 ? "disabled" : "") + '>Anterior</button> ' +
            '<button class="button secondary commercial-page" data-resource="' + resource +
            '" data-direction="1" ' + (offset + limit >= total ? "disabled" : "") + '>Siguiente</button></div></div>';
    }

    function installCommercialPager() {
        content.querySelectorAll(".commercial-page").forEach(function (button) {
            button.addEventListener("click", async function () {
                const resource = button.dataset.resource;
                const delta = Number(button.dataset.direction) * COMMERCIAL_PAGE_SIZE;
                commercialOffsets[resource] = Math.max(0, commercialOffsets[resource] + delta);
                await renderRoute();
            });
        });
    }

    function installCommercialFilters() {
        content.querySelectorAll(".commercial-filter").forEach(function (select) {
            select.addEventListener("change", async function () {
                const resource = select.dataset.resource;
                const field = select.dataset.filter;
                commercialFilters[resource][field] = select.value;
                commercialOffsets[resource] = 0;
                await renderRoute();
            });
        });
    }

    function commercialFilter(resource, field, label, options) {
        const selected = (commercialFilters[resource] || {})[field] || "";
        return '<div class="field"><label>' + escapeHtml(label) +
            '</label><select class="commercial-filter" data-resource="' + resource +
            '" data-filter="' + field + '"><option value="">Todos</option>' +
            options.map(function (option) {
                return '<option value="' + escapeHtml(option) + '" ' +
                    (selected === option ? "selected" : "") + ">" + escapeHtml(option) + "</option>";
            }).join("") + "</select></div>";
    }

    function translated(value) {
        if (value && typeof value === "object") return value.es || value.en || "";
        return value || "";
    }

    function translationInputs(fields) {
        return fields.map(function (field) {
            return '<fieldset class="field full translation-field"><legend>' +
                escapeHtml(field[1]) + '</legend><div class="field"><label>Español</label><input name="' +
                field[0] + '_es" required></div><p class="muted">Los demás idiomas se traducen automáticamente.</p></fieldset>';
        }).join("");
    }

    function readTranslations(formData, fields) {
        return fields.reduce(function (payload, field) {
            payload[field[0]] = {
                es: String(formData.get(field[0] + "_es") || "").trim()
            };
            return payload;
        }, {});
    }

    function contractTypeInput() {
        return '<div class="field"><label>Tipo de contrato</label><select name="contract_type" required>' +
            '<option value="">Selecciona un contrato</option>' +
            Object.keys(CONTRACT_TYPES).map(function (key) {
                return '<option value="' + key + '">' + escapeHtml(CONTRACT_TYPES[key].es) +
                    "</option>";
            }).join("") + "</select></div>";
    }

    function installCommercialCreateForm(formId, resource, scalarFields, translatedFields, message) {
        const form = document.getElementById(formId);
        if (!form) return;
        form.addEventListener("submit", async function (event) {
            event.preventDefault();
            const button = form.querySelector('button[type="submit"]');
            button.disabled = true;
            const formData = new FormData(form);
            const payload = readTranslations(formData, translatedFields);
            scalarFields.forEach(function (field) {
                const value = String(formData.get(field) || "").trim();
                payload[field] = field === "year" ? Number(value) : value;
            });
            if (resource === "jobs") {
                const selectedContract = CONTRACT_TYPES[String(formData.get("contract_type") || "")];
                if (!selectedContract) {
                    toast("Selecciona un tipo de contrato.", true);
                    button.disabled = false;
                    return;
                }
                payload.contract_type = selectedContract;
            }
            try {
                await api("/comercial/" + resource + "/", {
                    method: "POST",
                    body: JSON.stringify(payload)
                });
                toast(message);
                await renderRoute();
            } catch (error) {
                toast(error.message, true);
                button.disabled = false;
            }
        });
    }

    function statusEditor(resource, item, statuses) {
        const current = item.status;
        return '<select class="commercial-status" id="' + resource + '-status-' +
            escapeHtml(item.id) + '">' + statuses.map(function (value) {
                return '<option value="' + escapeHtml(value) + '" ' +
                    (value === current ? "selected" : "") + ">" + escapeHtml(value) + "</option>";
            }).join("") + '</select> <button class="button secondary commercial-status-save" data-resource="' +
            resource + '" data-id="' + escapeHtml(item.id) + '" data-select="' + resource + "-status-" +
            escapeHtml(item.id) + '">Guardar</button>';
    }

    function installCommercialStatusHandlers() {
        content.querySelectorAll(".commercial-status-save").forEach(function (button) {
            button.addEventListener("click", async function () {
                const select = document.getElementById(button.dataset.select);
                button.disabled = true;
                try {
                    await api("/comercial/" + button.dataset.resource + "/" + button.dataset.id + "/", {
                        method: "PATCH",
                        body: JSON.stringify({ status: select.value })
                    });
                    toast("Estado actualizado.");
                    await renderRoute();
                } catch (error) {
                    toast(error.message, true);
                    button.disabled = false;
                }
            });
        });
    }

    function editCommercialInput(name, label, value, type) {
        const yearConstraints = name === "year" ? ' min="1900" max="2100"' : "";
        return '<div class="field"><label>' + escapeHtml(label) + '</label><input name="' +
            name + '" type="' + (type || "text") + '" value="' + escapeHtml(value || "") +
            '"' + yearConstraints + ' required></div>';
    }

    function editCommercialSelect(name, label, values, current) {
        return '<div class="field"><label>' + escapeHtml(label) + '</label><select name="' +
            name + '" required>' + values.map(function (value) {
                return '<option value="' + escapeHtml(value) + '" ' +
                    (value === current ? "selected" : "") + ">" + escapeHtml(value) + "</option>";
            }).join("") + "</select></div>";
    }

    function openCommercialEditor(resource, item) {
        let dialog = content.querySelector("#commercial-edit-dialog");
        if (!dialog) {
            dialog = document.createElement("dialog");
            dialog.id = "commercial-edit-dialog";
            content.appendChild(dialog);
        }

        const title = translated(item.title);
        const fields = resource === "jobs" ?
            editCommercialSelect("area", "Área", ["Acabados", "Eléctricas", "Limpieza"], item.area) +
            editCommercialInput("location", "Ubicación", item.location) +
            editCommercialInput("title_es", "Cargo (español)", translated(item.title)) +
            editCommercialInput("requirements_es", "Requisitos (español)", translated(item.requirements)) :
            editCommercialSelect("category", "Categoría", ["Drywall", "Pintura", "Eléctricas", "Limpieza"], item.category) +
            editCommercialSelect("status", "Estado", ["En ejecución", "Finalizada"], item.status) +
            editCommercialInput("location", "Ubicación", item.location) +
            editCommercialInput("year", "Año", item.year, "number") +
            editCommercialInput("area_es", "Área (español)", translated(item.area)) +
            editCommercialInput("norm_es", "Norma (español)", translated(item.norm)) +
            editCommercialInput("title_es", "Título (español)", title) +
            editCommercialInput("short_es", "Resumen (español)", translated(item.short)) +
            editCommercialInput("scope_es", "Alcance (español)", translated(item.scope));
        let contractSelect = "";
        if (resource === "jobs") {
            const currentContract = translated(item.contract_type);
            const matchingCode = Object.keys(CONTRACT_TYPES).find(function (key) {
                return CONTRACT_TYPES[key].es === currentContract;
            });
            contractSelect = '<div class="field"><label>Tipo de contrato</label><select name="contract_type" required>' +
                Object.keys(CONTRACT_TYPES).map(function (key) {
                    return '<option value="' + key + '" ' +
                        (matchingCode === key ? "selected" : "") + ">" +
                        escapeHtml(CONTRACT_TYPES[key].es) + "</option>";
                }).join("") +
                (matchingCode ? "" : '<option value="custom" selected>' +
                    escapeHtml(currentContract || "Tipo actual") + "</option>") +
                "</select></div>";
        }
        dialog.innerHTML = '<div class="commercial-dialog-heading"><h2>Editar ' +
            escapeHtml(resource === "jobs" ? "vacante" : "proyecto") + '</h2><button class="button secondary commercial-dialog-close" type="button" aria-label="Cerrar">Cerrar</button></div>' +
            '<form id="commercial-edit-form"><div class="form-grid">' + fields + contractSelect +
            '</div><p class="muted">Los textos en español se traducen automáticamente antes de guardarse.</p>' +
            '<div class="form-actions"><button class="button" type="submit">Guardar cambios</button></div></form>';
        dialog.querySelector(".commercial-dialog-close").addEventListener("click", function () {
            dialog.close();
        });
        dialog.showModal();

        dialog.querySelector("#commercial-edit-form").addEventListener("submit", async function (event) {
            event.preventDefault();
            const form = event.currentTarget;
            const formData = new FormData(form);
            const payload = {};
            const localized = function (field) {
                return { es: String(formData.get(field + "_es") || "").trim() };
            };
            if (resource === "jobs") {
                payload.area = String(formData.get("area"));
                payload.location = String(formData.get("location") || "").trim();
                payload.title = localized("title");
                payload.requirements = localized("requirements");
                const contractCode = String(formData.get("contract_type") || "");
                payload.contract_type = contractCode === "custom" ?
                    item.contract_type : CONTRACT_TYPES[contractCode];
            } else {
                payload.category = String(formData.get("category"));
                payload.status = String(formData.get("status"));
                payload.location = String(formData.get("location") || "").trim();
                payload.year = Number(formData.get("year"));
                ["area", "norm", "title", "short", "scope"].forEach(function (field) {
                    payload[field] = localized(field);
                });
            }
            const saveButton = form.querySelector('button[type="submit"]');
            saveButton.disabled = true;
            try {
                await api("/comercial/" + resource + "/" + item.id + "/", {
                    method: "PATCH",
                    body: JSON.stringify(payload)
                });
                toast(resource === "jobs" ? "Vacante actualizada." : "Proyecto actualizado.");
                dialog.close();
                await renderRoute();
            } catch (error) {
                toast(error.message, true);
                saveButton.disabled = false;
            }
        });
    }

    function installCommercialEditHandlers(resource, records) {
        const recordsById = new Map(records.map(function (record) {
            return [String(record.id), record];
        }));
        content.querySelectorAll(".commercial-edit").forEach(function (button) {
            button.addEventListener("click", function () {
                const item = recordsById.get(button.dataset.id);
                if (item) openCommercialEditor(resource, item);
            });
        });
    }

    async function renderCompanyQuotes() {
        const response = await commercialList("quotes");
        const quotes = commercialItems(response);
        const statuses = ["new", "in_progress", "contacted", "won", "lost"];
        content.innerHTML = pageHeading("Cotizaciones del sitio web", "Solicitudes recibidas desde shalombiladi.com.") +
            '<section class="grid"><article class="card span-12"><h3>Cotizaciones recibidas</h3>' +
            table(["Referencia", "Cliente / empresa", "Contacto", "Servicios", "Mensaje", "Fecha", "Estado"], quotes.map(function (quote) {
                const services = Array.isArray(quote.services) ? quote.services.join(", ") : translated(quote.services);
                const name = quote.name || "";
                return [escapeHtml(quote.reference), escapeHtml(name + (quote.company ? " · " + quote.company : "")),
                    escapeHtml([quote.email, quote.phone].filter(Boolean).join(" · ")), escapeHtml(services),
                    escapeHtml(quote.message), escapeHtml(quote.created_at),
                    statusEditor("quotes", quote, statuses)];
            }), "No hay cotizaciones recibidas.") + commercialPager("quotes", response) + "</article></section>";
        installCommercialStatusHandlers();
        installCommercialPager();
    }

    async function renderCompanyJobs() {
        const response = await commercialList("jobs");
        const jobs = commercialItems(response);
        content.innerHTML = pageHeading("Ofertas laborales", "Administra las vacantes publicadas en shalombiladi.com.") +
            '<section class="grid"><article class="card span-12"><div class="preview-section-heading"><h3>Vacantes</h3>' +
            '<div class="commercial-controls">' + commercialFilter("jobs", "area", "Área", ["Acabados", "Eléctricas", "Limpieza"]) +
            '</div></div>' + table(["Cargo", "Área", "Ubicación", "Contrato", "Estado", "Acción"], jobs.map(function (job) {
                const action = job.status === "open" ?
                    '<button class="button secondary job-close" data-id="' + escapeHtml(job.id) + '">Cerrar</button>' :
                    '<button class="button secondary job-reopen" data-id="' + escapeHtml(job.id) + '">Reabrir</button>';
                return [escapeHtml(translated(job.title)), escapeHtml(job.area), escapeHtml(job.location),
                    escapeHtml(translated(job.contract_type)), escapeHtml(job.status),
                    '<button class="button secondary commercial-edit" data-id="' + escapeHtml(job.id) +
                    '">Editar</button> ' + action];
            }), "No hay vacantes registradas.") + commercialPager("jobs", response) +
            '</article><details class="section-disclosure span-12"><summary>Crear vacante</summary><article class="card">' +
            '<form id="commercial-job-form"><div class="form-grid">' +
            '<div class="field"><label>Área</label><select name="area" required><option value="">Selecciona un área</option><option>Acabados</option><option>Eléctricas</option><option>Limpieza</option></select></div>' +
            '<div class="field"><label>Ubicación</label><input name="location" required></div>' +
            contractTypeInput() +
            translationInputs([["title", "Cargo"], ["requirements", "Requisitos"]]) +
            '</div><div class="form-actions"><button class="button" type="submit">Crear vacante</button></div></form>' +
            '</article></details></section>';
        installCommercialPager();
        installCommercialFilters();
        installCommercialEditHandlers("jobs", jobs);
        installCommercialCreateForm(
            "commercial-job-form", "jobs", ["area", "location"],
            [["title", "Cargo"], ["requirements", "Requisitos"]],
            "Vacante creada."
        );
        content.querySelectorAll(".job-close").forEach(function (button) {
            button.addEventListener("click", function () { updateJob(button.dataset.id, "DELETE"); });
        });
        content.querySelectorAll(".job-reopen").forEach(function (button) {
            button.addEventListener("click", function () { updateJob(button.dataset.id, "PATCH"); });
        });
    }

    async function updateJob(id, method) {
        try {
            await api("/comercial/jobs/" + id + "/", {
                method: method,
                body: method === "PATCH" ? JSON.stringify({ status: "open" }) : undefined
            });
            toast(method === "DELETE" ? "Vacante cerrada." : "Vacante reabierta.");
            await renderRoute();
        } catch (error) {
            toast(error.message, true);
        }
    }

    async function renderCompanyProjects() {
        const response = await commercialList("projects");
        const projects = commercialItems(response);
        content.innerHTML = pageHeading("Portafolio", "Administra los proyectos publicados en shalombiladi.com.") +
            '<section class="grid"><article class="card span-12"><div class="preview-section-heading"><h3>Proyectos</h3>' +
            '<div class="commercial-controls">' +
            commercialFilter("projects", "category", "Categoría", ["Drywall", "Pintura", "Eléctricas", "Limpieza"]) +
            commercialFilter("projects", "status", "Estado", ["En ejecución", "Finalizada"]) +
            '</div></div>' + table(["Proyecto", "Categoría", "Ubicación", "Año", "Visibilidad", "Acción"], projects.map(function (project) {
                const action = project.visibility === "archived" ?
                    '<button class="button secondary project-restore" data-id="' + escapeHtml(project.id) + '">Restaurar</button>' :
                    '<button class="button secondary project-archive" data-id="' + escapeHtml(project.id) + '">Archivar</button>';
                return [escapeHtml(translated(project.title)), escapeHtml(project.category), escapeHtml(project.location),
                    escapeHtml(project.year), escapeHtml(project.visibility),
                    '<button class="button secondary commercial-edit" data-id="' + escapeHtml(project.id) +
                    '">Editar</button> ' + action];
            }), "No hay proyectos registrados.") + commercialPager("projects", response) +
            '</article><details class="section-disclosure span-12"><summary>Crear proyecto</summary><article class="card">' +
            '<form id="commercial-project-form"><div class="form-grid">' +
            '<div class="field"><label>Categoría</label><select name="category" required><option value="">Selecciona una categoría</option><option>Drywall</option><option>Pintura</option><option>Eléctricas</option><option>Limpieza</option></select></div>' +
            '<div class="field"><label>Estado de obra</label><select name="status" required><option value="">Selecciona un estado</option><option>En ejecución</option><option>Finalizada</option></select></div>' +
            '<div class="field"><label>Ubicación</label><input name="location" required></div>' +
            '<div class="field"><label>Año</label><input type="number" name="year" min="1900" max="2100" required></div>' +
            translationInputs([["area", "Área"], ["norm", "Norma"], ["title", "Título"], ["short", "Resumen"], ["scope", "Alcance"]]) +
            '</div><div class="form-actions"><button class="button" type="submit">Crear proyecto</button></div></form>' +
            '</article></details></section>';
        installCommercialPager();
        installCommercialFilters();
        installCommercialEditHandlers("projects", projects);
        installCommercialCreateForm(
            "commercial-project-form", "projects", ["category", "status", "location", "year"],
            [["area", "Área"], ["norm", "Norma"], ["title", "Título"], ["short", "Resumen"], ["scope", "Alcance"]],
            "Proyecto creado."
        );
        content.querySelectorAll(".project-archive").forEach(function (button) {
            button.addEventListener("click", function () { updateProject(button.dataset.id, "DELETE"); });
        });
        content.querySelectorAll(".project-restore").forEach(function (button) {
            button.addEventListener("click", function () { updateProject(button.dataset.id, "PATCH"); });
        });
    }

    async function updateProject(id, method) {
        try {
            await api("/comercial/projects/" + id + "/", {
                method: method,
                body: method === "PATCH" ? JSON.stringify({ visibility: "published" }) : undefined
            });
            toast(method === "DELETE" ? "Proyecto archivado." : "Proyecto restaurado.");
            await renderRoute();
        } catch (error) {
            toast(error.message, true);
        }
    }

    async function renderCompanyApplications() {
        const response = await commercialList("applications");
        const applications = commercialItems(response);
        const statuses = ["new", "reviewing", "interview", "selected", "rejected"];
        content.innerHTML = pageHeading("Postulaciones recibidas", "Consulta candidatos y actualiza el proceso de selección.") +
            '<section class="grid"><article class="card span-12"><h3>Postulaciones</h3>' +
            table(["Número", "Candidato", "Oferta", "Ciudad", "Experiencia", "Fecha", "CV", "Estado"], applications.map(function (application) {
                return [escapeHtml(application.application_number),
                    escapeHtml((application.name || "") + (application.identity_document ? " · " + application.identity_document : "")),
                    escapeHtml(application.role_title), escapeHtml(application.city),
                    escapeHtml(application.experience_years), escapeHtml(application.created_at),
                    privateFileActions(
                        "/comercial/applications/" + application.id + "/cv/",
                        "CV · " + (application.name || "Candidato"),
                        "Ver CV",
                        application.cv_filename || "cv.pdf"
                    ),
                    statusEditor("applications", application, statuses)];
            }), "No hay postulaciones recibidas.") + commercialPager("applications", response) + "</article></section>";
        installCommercialStatusHandlers();
        installCommercialPager();
    }

    async function renderCompanyAudit() {
        const response = await commercialList("audit");
        const records = commercialItems(response);
        const filters = commercialFilters.audit || {};
        content.innerHTML = pageHeading("Auditoría del sitio web", "Consulta los cambios registrados en cotizaciones, postulaciones, vacantes y proyectos.") +
            '<section class="grid"><article class="card span-12"><form id="commercial-audit-filter" class="commercial-controls">' +
            '<div class="field"><label>Tipo de entidad</label><select name="entity_type">' +
            '<option value="">Todas</option>' + ["quote", "application", "job", "project"].map(function (type) {
                return '<option value="' + type + '" ' +
                    (filters.entity_type === type ? "selected" : "") + ">" + type + "</option>";
            }).join("") + '</select></div><div class="field"><label>ID de entidad</label><input name="entity_id" type="number" min="1" value="' +
            escapeHtml(filters.entity_id || "") + '"></div><div class="form-actions"><button class="button" type="submit">Filtrar</button> ' +
            '<button class="button secondary" type="reset">Limpiar</button></div></form>' +
            table(["Entidad", "ID", "Acción", "Usuario", "Detalles", "Fecha"], records.map(function (record) {
                const details = record.details && typeof record.details === "object" ?
                    JSON.stringify(record.details) : record.details;
                return [escapeHtml(record.entity_type), escapeHtml(record.entity_id),
                    escapeHtml(record.action), escapeHtml(record.actor),
                    escapeHtml(details), escapeHtml(record.created_at)];
            }), "No hay registros de auditoría.") + commercialPager("audit", response) +
            "</article></section>";
        installCommercialPager();
        const filterForm = document.getElementById("commercial-audit-filter");
        filterForm.addEventListener("submit", async function (event) {
            event.preventDefault();
            const formData = new FormData(filterForm);
            const entityType = String(formData.get("entity_type") || "");
            const entityId = String(formData.get("entity_id") || "").trim();
            if (Boolean(entityType) !== Boolean(entityId)) {
                toast("Para filtrar auditoría, selecciona el tipo y el ID de entidad.", true);
                return;
            }
            commercialFilters.audit = entityType ?
                { entity_type: entityType, entity_id: entityId } : {};
            commercialOffsets.audit = 0;
            await renderRoute();
        });
        filterForm.addEventListener("reset", function () {
            commercialFilters.audit = {};
            commercialOffsets.audit = 0;
            window.setTimeout(renderRoute, 0);
        });
    }

    async function renderRoute() {
        const path = window.location.hash.replace("#", "") || "inicio";
        pageDescription.hidden = true;
        pageDescription.textContent = "";
        pageStatus.hidden = true;
        pageStatus.textContent = "";
        pageTitle.textContent = "SHALOM CONSTRUCTOR S.A.S.";
        const personMatch = /^persona\/(\d+)\/([a-z-]+)$/.exec(path);
        const route = personMatch ? "personas" : path;
        const allowed = navItems().concat(companyWebsiteItems()).map(function (item) { return item[0]; });
        const canManagePeople = currentUser.rol === "ADMIN" || currentUser.rol === "RRHH";
        const employeeDetailMode = Boolean(personMatch && canManagePeople);
        document.body.classList.toggle("employee-detail-mode", employeeDetailMode);
        if (!employeeDetailMode) document.body.classList.remove("employee-sidebar-collapsed");
        if ((personMatch && !canManagePeople) || !allowed.includes(route)) {
            window.location.hash = "inicio";
            return;
        }
        setNavigation(route);
        const isCollaborator = currentUser.rol === "COLABORADOR";
        document.body.classList.toggle("collaborator-mode", isCollaborator);
        collaboratorTheme.hidden = !isCollaborator;
        if (isCollaborator) {
            let theme = "light";
            try {
                const savedTheme = localStorage.getItem("gesdoc-colaborador-tema");
                if (savedTheme === "light" || savedTheme === "dark") theme = savedTheme;
            } catch (_) {}
            document.body.dataset.theme = theme;
        } else {
            delete document.body.dataset.theme;
        }
        try {
            if (route === "inicio" && currentUser.rol === "COLABORADOR") {
                sectionTitle.textContent = "Mi portal";
                await renderCollaboratorHome();
            } else if (route === "inicio") {
                sectionTitle.textContent = currentUser.rol === "ADMIN" ? "Dashboard" : "Panel de gestión";
                await renderDashboard();
            } else if (route === "personas") {
                if (personMatch) {
                    sectionTitle.textContent = "Expediente del empleado";
                    await renderEmployeeDetail(personMatch[1], personMatch[2]);
                } else {
                    sectionTitle.textContent = "Personas y dotación";
                    await renderEmployeeWorkspace();
                }
            } else if (route === "cuentas" && currentUser.rol === "ADMIN") {
                sectionTitle.textContent = "Cuentas / correos";
                await renderAccountManagement();
            } else if (route === "documentos" && currentUser.rol === "COLABORADOR") {
                sectionTitle.textContent = "Mis documentos";
                await renderMyDocuments();
            } else if (route === "documentos") {
                sectionTitle.textContent = "Archivo corporativo";
                await renderCompanyDocuments();
            } else if (route === "dotacion") {
                sectionTitle.textContent = "Mi dotación";
                await renderCollaboratorDotation();
            } else if (route === "actividad" && currentUser.rol === "ADMIN") {
                sectionTitle.textContent = "Actividad";
                await renderActivities();
            } else if (route === "cotizaciones") {
                sectionTitle.textContent = "Cotizaciones";
                await renderCompanyQuotes();
            } else if (route === "ofertas") {
                sectionTitle.textContent = "Ofertas laborales";
                await renderCompanyJobs();
            } else if (route === "proyectos") {
                sectionTitle.textContent = "Portafolio";
                await renderCompanyProjects();
            } else if (route === "postulaciones") {
                sectionTitle.textContent = "Postulaciones";
                await renderCompanyApplications();
            } else if (route === "auditoria") {
                sectionTitle.textContent = "Auditoría del sitio";
                await renderCompanyAudit();
            }
        } catch (error) {
            content.innerHTML = '<div class="error-panel"><strong>No se pudo cargar esta sección.</strong><p>' +
                escapeHtml(error.message) + "</p></div>";
        }
    }

    async function start() {
        menuToggle.addEventListener("click", function () {
            setSidebarOpen(!sidebar.classList.contains("open"));
        });
        sidebarBackdrop.addEventListener("click", function () { setSidebarOpen(false); });
        notificationToggle.addEventListener("click", function () {
            const isOpen = notificationPanel.hidden;
            notificationPanel.hidden = !isOpen;
            notificationToggle.setAttribute("aria-expanded", String(isOpen));
            if (isOpen) refreshNotifications(true);
        });
        notificationReadAll.addEventListener("click", async function () {
            notificationReadAll.disabled = true;
            try {
                await api("/notificaciones/leer-todas/", { method: "POST" });
                await refreshNotifications(true);
            } catch (error) {
                notificationError = error.message;
                renderNotifications();
            } finally {
                notificationReadAll.disabled = false;
            }
        });
        notificationList.addEventListener("click", async function (event) {
            if (!(event.target instanceof Element)) return;
            const item = event.target.closest("[data-notification-id]");
            if (!item) return;
            item.disabled = true;
            try {
                await api(
                    "/notificaciones/" + encodeURIComponent(item.dataset.notificationId) + "/leer/",
                    { method: "POST" }
                );
                const destination = safeNotificationUrl(item.dataset.notificationUrl);
                notificationPanel.hidden = true;
                notificationToggle.setAttribute("aria-expanded", "false");
                await refreshNotifications(false);
                if (window.location.hash !== destination) window.location.hash = destination;
            } catch (error) {
                item.disabled = false;
                toast(error.message, true);
            }
        });
        document.addEventListener("click", function (event) {
            if (!topbarActions.contains(event.target)) {
                notificationPanel.hidden = true;
                notificationToggle.setAttribute("aria-expanded", "false");
            }
        });
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") setSidebarOpen(false);
            if (event.key === "Escape" && !notificationPanel.hidden) {
                notificationPanel.hidden = true;
                notificationToggle.setAttribute("aria-expanded", "false");
                notificationToggle.focus();
            }
        });
        try {
            const csrf = await fetch(apiBase + "/csrf/?_=" + Date.now(), {
                credentials: "include",
                cache: "no-store",
                headers: { Accept: "application/json" }
            });
            let csrfData;
            try {
                csrfData = await csrf.json();
            } catch (_) {
                throw new Error(
                    "No se pudo iniciar la protección CSRF (HTTP " + csrf.status +
                    "): el servidor no devolvió JSON."
                );
            }
            if (!csrf.ok) {
                const detail = typeof csrfData.detail === "string" ?
                    csrfData.detail : "respuesta no exitosa del servidor.";
                throw new Error(
                    "No se pudo iniciar la protección CSRF (HTTP " + csrf.status + "): " + detail
                );
            }
            if (typeof csrfData.csrfToken !== "string" || csrfData.csrfToken === "") {
                throw new Error(
                    "No se pudo iniciar la protección CSRF (HTTP " + csrf.status +
                    "): falta el token en la respuesta."
                );
            }
            csrfToken = csrfData.csrfToken;
            currentUser = await api("/me/");
            currentUser.rol = normalizeRole(currentUser.rol);
            if (!navItems().length) throw new Error("El usuario no tiene un rol GesDoc habilitado.");
            notificationToggle.disabled = false;
            userSummary();
            window.addEventListener("hashchange", renderRoute);
            await renderRoute();
            await refreshNotifications(false);
            window.setInterval(function () {
                if (document.visibilityState === "visible") refreshNotifications(false);
            }, 60000);
        } catch (error) {
            if (error instanceof GesdocAccessDeniedError) {
                sectionTitle.textContent = "Acceso no habilitado";
                content.innerHTML = '<section class="grid"><article class="card span-12">' +
                    '<h2>Tu usuario no está activo en GesDoc</h2>' +
                    '<p>Tu cuenta de Auth es válida, pero no apareces como usuario activo en este sistema de gestión.</p>' +
                    '<p>Contacta con un administrador de GesDoc para solicitar que revise y habilite tu acceso.</p>' +
                    "</article></section>";
            } else if (error.message !== "Sesión expirada.") {
                content.innerHTML = '<div class="error-panel"><strong>Acceso no disponible.</strong><p>' +
                    escapeHtml(error.message) + "</p></div>";
            }
        }
    }

    start();
}());
