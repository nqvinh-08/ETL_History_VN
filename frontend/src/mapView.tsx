import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import type { MapMarker } from './types';

export function MapView({ markers, center }: { markers: MapMarker[]; center: [number, number] }) {
  return <MapContainer center={center} zoom={5} scrollWheelZoom={false} className="leaflet-map">
    <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
    {markers.map((marker) => <CircleMarker key={marker.place_id} center={[marker.latitude, marker.longitude]} radius={8} pathOptions={{ color: '#9c4336', fillColor: '#be5847', fillOpacity: 0.85 }}>
      <Popup><strong>{marker.name}</strong><br />{marker.event_count} sự kiện đã xác minh liên quan
        {marker.location_note && <><br />{marker.location_note}</>}
        {marker.citations?.map((citation, index) => <div key={`${citation.source_id}-${citation.file_page}-${index}`}>
          <strong>{citation.title}</strong>
          {citation.printed_page !== null && citation.printed_page !== undefined && <> · tr. in {citation.printed_page}</>}
          {citation.quote_text && <><br />“{citation.quote_text}”</>}
        </div>)}
      </Popup>
    </CircleMarker>)}
  </MapContainer>;
}
