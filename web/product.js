import { brand, html } from "/static/product-shared.js";

const root = document.getElementById("app");
const path = location.pathname.replace(/\/$/, "");

try {
  if (path.startsWith("/teacher")) {
    document.title = "Educator workspace · Anamnesis";
    const { renderTeacher } = await import("/static/teacher.js");
    await renderTeacher(root, path);
  } else {
    document.title = "Student workspace · Anamnesis";
    const { renderStudent } = await import("/static/student.js");
    await renderStudent(root, path);
  }
} catch (error) {
  root.innerHTML = `<header class="student-header">${brand()}</header>
    <main id="workspace-main" class="student-main"><div class="empty-state" role="alert">
      <h1>Unable to open this page</h1><p>${html(error.message)}</p><a class="button secondary" href="${path.startsWith("/teacher") ? "/teacher" : "/student"}">Return to overview</a>
    </div></main>`;
} finally {
  root.removeAttribute("aria-busy");
}
