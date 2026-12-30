-- Règles métier et de cohérence. Chaque ligne renvoyée est une anomalie, avec la règle enfreinte.
-- Zéro ligne = test réussi.
select 'activite_valeurs_invalides' as regle, id_activite::text as cle
from {{ source('clean', 'fact_activite') }}
where distance_m < 0 or date_fin <= date_debut or date_debut > now()

union all
select 'activite_type_inconnu', a.id_activite::text
from {{ source('clean', 'fact_activite') }} a
left join (select distinct type_activite from {{ source('clean', 'ref_sport') }}) r using (type_activite)
where r.type_activite is null

union all
select 'trajet_incoherent_avec_seuil', id_salarie::text
from {{ source('clean', 'fact_trajet_valide') }}
where (statut = 'valide' and distance_km > seuil_km)
   or (statut = 'incoherent' and (distance_km is null or distance_km <= seuil_km))

union all
select 'prime_incoherente', id_salarie::text
from {{ ref('eligibilite_salarie') }}
where (eligible_prime and statut_trajet <> 'valide')
   or (eligible_prime and montant_prime <= 0)
   or (not eligible_prime and montant_prime <> 0)

union all
select 'kpi_different_du_detail', null
from (select sum(cout_prime) as prime, sum(cout_jours) as jours from {{ ref('kpi_cout') }}) k,
     (select sum(montant_prime) as prime, sum(cout_jours) as jours from {{ ref('eligibilite_salarie') }}) d
where abs(k.prime - d.prime) > 0.01 or abs(k.jours - d.jours) > 0.01
