using Microsoft.AspNetCore.Components.Web;
using Microsoft.AspNetCore.Components.WebAssembly.Hosting;
using web_blazor;

var builder = WebAssemblyHostBuilder.CreateDefault(args);
builder.RootComponents.Add<App>("#app");
builder.RootComponents.Add<HeadOutlet>("head::after");

// Registramos la dirección de tu API de FastAPI
builder.Services.AddScoped(sp => new HttpClient 
{ 
    BaseAddress = new Uri("https://api.cantoroz.uk/") 
});

await builder.Build().RunAsync();
