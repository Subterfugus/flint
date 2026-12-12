import QtQuick

Question {
    title: Texts.failedTitle
    body: Texts.failedBody.arg(now.bootKeyboardName)
    nextText: Texts.failedRetry
    onNext: setup.retryCheck()
    otherText: Texts.failedOther
    onOther: setup.otherPassword()
}
