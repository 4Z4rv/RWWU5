//=============================================================================
// NoMessageFace.js
//=============================================================================
/*:
 * @plugindesc Hide the face (avatar) in the message window.
 * @help Show Text vẫn chọn Face như cũ, nhưng khung hội thoại sẽ không vẽ avatar
 * và chữ sẽ bắt đầu từ mép trái.
 */
(function() {
  Window_Message.prototype.drawMessageFace = function() {};
  Window_Message.prototype.newLineX = function() { return 0; };
})();
