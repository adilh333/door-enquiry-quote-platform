document.addEventListener("DOMContentLoaded", () => {
  const chat = document.querySelector(".chat");
  if (chat) {
    chat.scrollTop = chat.scrollHeight;
  }
});
