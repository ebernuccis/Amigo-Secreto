
let amigosLista = [];

function agregarAmigo() {
    var amigo = document.getElementById("amigo").value;

    if (amigo === "") {
        alert("Por favor, ingresa un nombre el campo es obligatorio!");
    }

    else if (amigosLista.includes(amigo)) {
        alert("El amigo ya está en la lista.");
    }

    else{
        amigosLista.push(amigo);

        var lista = document.getElementById("listaAmigos");
        lista.innerHTML = ""; // Limpiar la lista antes de agregar nuevos amigos
        for (let i = 0; i < amigosLista.length; i++) {
        
            lista.innerHTML += "<li>" + amigosLista[i] + "</li>";
        }
        document.getElementById("amigo").value = ""; // Limpia el campo de entrada donde se añaden los amigos
    }
}

function sortearAmigo() {
    if (amigosLista.length === 0) {
        alert("No hay amigos en la lista para sortear.");
        return;
    }
    var ganador = amigosLista[Math.floor(Math.random() * amigosLista.length)];
    document.getElementById("resultado").innerHTML = "El amigo secreto es: " + ganador;
    amigosLista = amigosLista.filter(amigo => amigo !== ganador); // Eliminar el ganador.
}