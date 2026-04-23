// async function runAgent() {
//     const res = await fetch("/run-agent", {
//         method: "POST",
//         headers: {
//             "Content-Type": "application/json"
//         },
//         body: JSON.stringify({ trigger: "check email" })
//     });

//     const data = await res.json();
//     document.getElementById("output").innerText = data.response;
// }